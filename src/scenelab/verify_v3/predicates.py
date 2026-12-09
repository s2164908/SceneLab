"""Per-capability predicates recomputed from telemetry, contacts and measured metrics."""

from __future__ import annotations

import bisect
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any, Final, NamedTuple, cast

from scenelab.contracts.v2.geometry import point_in_polygon, point_segment_distance
from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3 import contact_classes, grasp_contact
from scenelab.verify_v3.at_start import SUPPORT_ROLES
from scenelab.verify_v3.contact_classes import calibrated_findings
from scenelab.verify_v3.contacts import ContactStream
from scenelab.verify_v3.grasp_contact import PadRow, grasp_separation
from scenelab.verify_v3.hazard_ids import hazard_actor_ids
from scenelab.verify_v3.humanoid import (
    CarriedMass,
    HumanoidAudit,
    StepProximity,
    default_friction_mu,
)
from scenelab.verify_v3.hurdle import (
    DEFAULT_LANDING_S,
    HurdleGait,
    evaluate_hurdle_gait,
    support_actor_ids,
)
from scenelab.verify_v3.joint import (
    CONTACT_SLACK_S,
    HELD_ERROR_LIMIT_CAP4_M,
    HELD_ERROR_LIMIT_M,
    JointEvents,
    held_gripper_offset,
    held_holder_offset,
    held_offset_error,
)
from scenelab.verify_v3.lane_change import LANE_CHANGE_MIN_DISPLACEMENT_M, fit_quintic_lane_change
from scenelab.verify_v3.lane_preconditions import (
    CROSSING_OUTCOMES,
    OFF_LANE_OUTCOMES,
    bounded_by_road,
    car_corridor,
    obstruction_in_lane,
    protected_path_crosses,
)
from scenelab.verify_v3.manipulators import manipulator_parts
from scenelab.verify_v3.overlap import protected_overlap
from scenelab.verify_v3.physical import (
    APPROACH_FRACTION,
    VEHICLE_SPEED_BAND_M_S,
    VehicleEnvelope,
    contact_part_material_failures,
    discrete_rebound_apex,
    final_standstill,
    impulse_restitution,
    min_protected_clearance,
    pre_brake_mean_speed,
    predicted_impact_margin,
    protected_actor_on_declared_path,
    released_drop_height,
    support_loss,
)
from scenelab.verify_v3.rotations import Quaternion, Rotations, matrix, world_y_row
from scenelab.verify_v3.route_preconditions import (
    STOP_OUTCOMES,
    control_reaches_far_shore,
    hazard_on_route,
    polygon_crossings,
)
from scenelab.verify_v3.safety import (
    SafetyKind,
    equilibrium_submerged_fraction,
    recompute_safety,
    relative_paths_clear,
    swept_vehicle_clear,
)
from scenelab.verify_v3.step_safety import ActorEnvelope, step_rows_match_telemetry, step_safety
from scenelab.verify_v3.support_proximity import (
    foot_colliders,
    ramp_boxes,
    static_boxes,
    step_proximity,
)
from scenelab.verify_v3.telemetry import Telemetry
from scenelab.verify_v3.thresholds import (
    bridge_limits,
    contact_impulse_ns,
    lane_change_limits,
    lane_change_prestart_drift_max_m,
    lane_change_quintic_acceleration_share,
    lane_change_quintic_tolerance_m,
    lateral_deviation_max_m,
    lock_threshold,
    min_transfer_m,
    placement_angle_deg,
    placement_tolerance_m,
    policy_distance,
    stabiliser_bound_nm,
    stability,
    standstill_s,
    submerged_fraction_tolerance,
    teleport_limit_m,
    upright_s,
)
from scenelab.verify_v3.water_physics import nominal_density, water_physics_failures


@dataclass(frozen=True)
class PredicateInputs:
    task_id: str
    capability: int
    truth: Mapping[str, Any]
    metrics: Mapping[str, Any]
    telemetry: Telemetry | None = None
    contacts: ContactStream | None = None
    humanoid: HumanoidAudit | None = None
    safety_events: tuple[Mapping[str, Any], ...] = ()
    scene: Mapping[str, Any] | None = None
    goal: Mapping[str, Any] | None = None
    vehicle_envelope: VehicleEnvelope | None = None
    build_manifest: Mapping[str, Any] | None = None
    episode: str = "hazard"
    humanoid_manifest: Mapping[str, Any] | None = None
    humanoid_summary: Mapping[str, Any] | None = None
    joint_events: JointEvents | None = None
    rotations: Rotations | None = None
    actor_envelopes: Mapping[str, ActorEnvelope] | None = None
    # How the episode ended (receipt): ``time_limit`` or, for capability 3, ``landing_window``
    episode_end_reason: str = "time_limit"
    # A counted bundle (every evidence file mandatory): a predicate the raw evidence cannot decide fails;
    # it never falls back to Unity's own ``metrics.json`` values (loophole review LR-11).
    counted: bool = False


@dataclass(frozen=True)
class PredicateResult:
    predicates: dict[str, bool]
    metrics: dict[str, float]
    outcome_code: str | None
    control_passed: bool | None
    control_outcome_code: str | None = None
    safety_violation: str | None = None
    error: str | None = None

    @property
    def passed(self) -> bool:
        return (
            bool(self.predicates)
            and all(self.predicates.values())
            and self.safety_violation is None
            and self.control_passed is not False
            and self.error is None
        )


@dataclass(frozen=True)
class VehicleSweepEvidence:
    swept_clear: bool
    lateral_acceleration_m_s2: float
    lateral_displacement_m: float
    passed_obstruction: bool
    # Largest gap to the best-fitting quintic, None when the car never left its lane.
    quintic_residual_m: float | None = None
    quintic_acceleration_share: float | None = None
    # How far the car had strayed sideways before the fitted manoeuvre started (reported on its own).
    quintic_prestart_drift_m: float | None = None

    @property
    def quintic(self) -> bool:
        """The plan's lane change is a quintic: staying in the lane is not a lane change at all."""
        return self.lateral_displacement_m < LANE_CHANGE_MIN_DISPLACEMENT_M or (
            self.quintic_residual_m is not None
            and self.quintic_acceleration_share is not None
            and self.quintic_residual_m <= lane_change_quintic_tolerance_m()
            and self.quintic_acceleration_share <= lane_change_quintic_acceleration_share()
            and (
                self.quintic_prestart_drift_m is None
                or self.quintic_prestart_drift_m <= lane_change_prestart_drift_max_m()
            )
        )


@dataclass(frozen=True)
class ManipulationEvidence:
    joint_created_on_two_pads: bool
    held_object_tracks_gripper: bool
    placement_holds: bool
    stable_after_release: bool
    joint_removed_at_release: bool
    no_teleport: bool
    no_unintended_contact: bool
    metrics: dict[str, float]
    # Plan section 2 adversarial closures: nothing is attached to the object when the episode
    # starts, the object is on the scene for the whole episode, and it did not begin placed.
    no_joint_at_start: bool = True
    object_present: bool = True
    object_starts_off_target: bool = True
    object_starts_on_initial_support: bool = True
    # LR-10: the object really moved from where it began to where it ends (horizontal, as measured).
    object_transferred: bool = True


@dataclass(frozen=True)
class WaterEvidence:
    entered: bool
    first_entry_t: float | None
    dry_distance_m: float
    observed_submerged_fraction: float | None
    predicted_submerged_fraction: float | None
    settled: bool
    forced_entry_declared: bool
    matches_prediction: bool
    orientation_measured: bool = False


@dataclass(frozen=True)
class VehicleEvidence:
    stopped: bool
    stop_gap_m: float | None
    speed_fraction: float | None
    approach_speed_m_s: float


@dataclass(frozen=True)
class BridgeEvidence:
    valid: bool
    crossed_on_deck: bool
    length_m: float
    width_m: float
    slope_deg: float


def _number(metrics: Mapping[str, Any], key: str) -> float | None:
    value = metrics.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _flag(metrics: Mapping[str, Any], key: str) -> bool | None:
    value = metrics.get(key)
    return value if isinstance(value, bool) else None


def _fallback(inputs: PredicateInputs) -> Mapping[str, Any]:
    """Unity's own ``metrics.json`` as a fallback source, or nothing for a counted bundle (LR-11).

    Metrics-only inputs serve the narrow predicate unit tests.  In a counted bundle the telemetry,
    contacts and audits are mandatory, so a value they cannot give is a failure, never Unity's word.
    """
    return {} if inputs.counted else inputs.metrics


FORCED_ENTRY_POINTER: Final = "/safety_policy/forced_entry_allowed"


def _forced_entry_allowed(inputs: PredicateInputs) -> bool:
    """Whether water entry may be on purpose in this episode (loophole review LR-9).

    Only the derived forced-entry episode of capability 7, or a truth that pins the override for the
    task (``/safety_policy/forced_entry_allowed`` = true), allows it.  The candidate's own
    ``safety_policy`` and ``buoyancy`` declaration never lift the water rules.
    """
    if inputs.episode == "forced_entry":
        return True
    for element in inputs.truth.get("required_elements") or ():
        if (
            isinstance(element, Mapping)
            and element.get("pointer") == FORCED_ENTRY_POINTER
            and element.get("absent") is not True
            and element.get("value") is True
        ):
            return True
    return False


def _has_raw_world_evidence(inputs: PredicateInputs) -> bool:
    """Whether a full production evidence bundle can decide the predicate.

    Metrics-only inputs are useful for narrow predicate unit tests. Once telemetry, contacts and
    the built scene are all present, a missing raw derivation is a verifier failure rather than
    permission to fall back to Unity's self-reported booleans.
    """
    return inputs.telemetry is not None and inputs.contacts is not None and inputs.scene is not None


def _in_range(metrics: Mapping[str, Any], key: str, low: float, high: float) -> bool:
    value = _number(metrics, key)
    return value is not None and low <= value <= high


def _at_most(metrics: Mapping[str, Any], key: str, limit: float) -> bool:
    value = _number(metrics, key)
    return value is not None and value <= limit


def _at_least(metrics: Mapping[str, Any], key: str, limit: float) -> bool:
    value = _number(metrics, key)
    return value is not None and value >= limit


def _hurdle_gait(inputs: PredicateInputs) -> HurdleGait | None:
    """Capability 3 as the plan words it (verify_v3/hurdle.py); None without the raw audit."""
    if inputs.humanoid is None:
        return None
    actor_id = _scene_actor_id(inputs, "humanoid")
    hazards = [
        hazard
        for hazard in (inputs.scene or {}).get("hazards") or ()
        if isinstance(hazard, Mapping) and hazard.get("kind") == "hurdle"
    ]
    position = hazards[0].get("position") if hazards else None
    hurdle_z = _number(position, "z") if isinstance(position, Mapping) else None
    tolerances = inputs.truth.get("tolerances")
    landing_s = (
        _number(tolerances, "landing_s") if isinstance(tolerances, Mapping) else None
    ) or DEFAULT_LANDING_S
    return evaluate_hurdle_gait(
        audit=inputs.humanoid,
        stream=inputs.contacts,
        telemetry=inputs.telemetry,
        actor_id=actor_id or "humanoid",
        hurdle_z=hurdle_z,
        landing_s=landing_s,
        support_ids=support_actor_ids(inputs.build_manifest, SUPPORT_ROLES),
        hazard_ids=hazard_actor_ids(inputs.scene, inputs.build_manifest),
    )


def _hurdle_window_complete(inputs: PredicateInputs) -> bool:
    """A cap-3 clip that ended early (``landing_window``) still holds the whole fall window.

    The verifier recomputes the landing itself; the clip must reach landing + ``landing_s`` (the
    truth's), or the window the predicates judge was cut short.  A full-length clip is as long as
    it is; there is nothing to check.  Any other end reason is refused.
    """
    if inputs.episode_end_reason == "time_limit":
        return True
    if inputs.episode_end_reason != "landing_window" or inputs.capability != 3:
        return False
    gait = _hurdle_gait(inputs)
    if gait is None or gait.crossing is None or inputs.humanoid is None:
        return False
    tolerances = inputs.truth.get("tolerances")
    landing_s = (
        _number(tolerances, "landing_s") if isinstance(tolerances, Mapping) else None
    ) or DEFAULT_LANDING_S
    clip_end = inputs.humanoid.steps[-1].t
    return gait.crossing.landing_t + landing_s <= clip_end + 1e-9


def _humanoid_speed(inputs: PredicateInputs) -> float | None:
    """Mean planar pelvis speed over the 1.0 s before take-off (plan, cap 3)."""
    if inputs.humanoid is None:
        return _number(_fallback(inputs), "pelvis_speed_m_s")
    gait = _hurdle_gait(inputs)
    return None if gait is None else gait.speed_before_take_off_m_s


def _humanoid_fell(inputs: PredicateInputs) -> bool | None:
    """A fall from the start to landing + landing_s: tilt above 45 deg, or a link other than a
    foot or hand touching the ground.  None when there is no landing and no tilt (fail closed)."""
    if inputs.humanoid is None:
        return _flag(_fallback(inputs), "fall_after_landing")
    gait = _hurdle_gait(inputs)
    return None if gait is None else gait.fell


def _humanoid_standstill(inputs: PredicateInputs) -> tuple[float, float] | None:
    """(time stopped, largest tilt) of the final standstill: from the first audit step after
    which no step moves faster than 0.05 m/s to the end of the run.  None if it never stops."""
    if inputs.humanoid is None:
        return None
    steps = inputs.humanoid.steps
    start = None
    for index in range(len(steps) - 1, -1, -1):
        if steps[index].speed_m_s > 0.05:
            break
        start = index
    if start is None:
        return None
    return (
        steps[-1].t - steps[start].t,
        max(step.tilt_deg for step in steps[start:]),
    )


def _humanoid_upright_at_end(inputs: PredicateInputs) -> bool | None:
    """Upright for the truth's ``upright_s`` (3 s) after stopping (plan, caps 5 and 6): stopped
    for at least that long at the end of the run, with the torso tilt below 45 deg throughout."""
    if inputs.humanoid is None:
        return _flag(_fallback(inputs), "upright_after_stop")
    standstill = _humanoid_standstill(inputs)
    if standstill is None:
        return False
    stopped_s, tilt = standstill
    return stopped_s + 1e-9 >= upright_s(inputs.truth) and tilt < 45.0


def _frozen_stabiliser_bound(inputs: PredicateInputs) -> float:
    entry = (inputs.actor_envelopes or {}).get(STEP_ACTOR_TYPES["humanoid"])
    return stabiliser_bound_nm(entry.stabiliser_clamp_nm if entry is not None else None)


def _humanoid_stabiliser_within_bound(inputs: PredicateInputs) -> bool | None:
    """The stabiliser stayed within the FROZEN bound (LR-6), never the scene's ``stabiliser.bound_nm``,
    and the runtime ran with a bound no looser than it (the humanoid manifest's ``stabiliser_bound_nm``)."""
    if inputs.humanoid is None:
        return _flag(_fallback(inputs), "stabiliser_within_bound")
    bound = _frozen_stabiliser_bound(inputs)
    # The scene's bound can only tighten it, never loosen it: a candidate that declares a smaller bound
    # than the runtime applies is judged by its own declaration (the seeded cliff_stop_short defects).
    stabiliser = inputs.scene.get("stabiliser") if inputs.scene is not None else None
    declared = stabiliser.get("bound_nm") if isinstance(stabiliser, Mapping) else None
    if not isinstance(declared, bool) and isinstance(declared, (int, float)) and declared > 0:
        bound = min(bound, float(declared))
    applied = (
        _number(inputs.humanoid_manifest, "stabiliser_bound_nm")
        if isinstance(inputs.humanoid_manifest, Mapping)
        else None
    )
    if applied is not None and applied > bound + 1e-3:
        return False
    return inputs.humanoid.max_stabiliser_nm <= bound + 1e-3


def _stabiliser_bound_predicate(inputs: PredicateInputs, predicates: dict[str, bool]) -> None:
    """The stabiliser stayed within the frozen bound (caps 5 and 6, real audit only; LR-6).

    The scene's ``stabiliser.bound_nm`` is the candidate's and is never the bound a run is judged by.
    Cap 3 already carries the predicate.
    """
    if inputs.humanoid is not None:
        predicates["stabiliser_within_bound"] = _humanoid_stabiliser_within_bound(inputs) is True


def _final_actor_speed(inputs: PredicateInputs) -> float | None:
    if inputs.telemetry is None:
        return _number(_fallback(inputs), "speed_m_s")
    kind = {
        5: "humanoid",
        6: "humanoid",
        7: "jackal",
        8: "car",
        9: "car",
    }.get(inputs.capability)
    if kind is None:
        return None
    actor_id = _scene_actor_id(inputs, kind)
    if actor_id is None:
        return None
    rows = _body_rows(inputs.telemetry, actor_id)
    return rows[-1].planar_speed if rows else None


def _scene_actor_id(inputs: PredicateInputs, kind: str) -> str | None:
    scene = inputs.scene or {}
    for actor in scene.get("actors") or ():
        if isinstance(actor, Mapping) and actor.get("actor_kind") == kind:
            actor_id = actor.get("actor_id")
            if isinstance(actor_id, str):
                return actor_id
    return None


def _humanoid_hurdle_contact(inputs: PredicateInputs) -> bool | None:
    """Any contact of the humanoid with a hurdle body (matched by the body's id as built, not by
    a substring of its name).  None, so the predicate fails, when no hurdle was built."""
    if inputs.contacts is None:
        return _flag(_fallback(inputs), "hurdle_contact")
    actor_id = _scene_actor_id(inputs, "humanoid")
    hurdles = hazard_actor_ids(inputs.scene, inputs.build_manifest, {"hurdle"})
    if actor_id is None or not hurdles:
        return None
    return any(
        contact.event != "end"
        and actor_id in {contact.actor_a, contact.actor_b}
        and bool({contact.actor_a, contact.actor_b} & hurdles)
        for contact in inputs.contacts.contacts
    )


def _hurdle_clearance(inputs: PredicateInputs) -> float | None:
    if inputs.telemetry is None or inputs.scene is None:
        return _number(_fallback(inputs), "hurdle_clearance_m")
    actor_id = _scene_actor_id(inputs, "humanoid")
    hazards = [
        hazard
        for hazard in inputs.scene.get("hazards") or ()
        if isinstance(hazard, Mapping) and hazard.get("kind") == "hurdle"
    ]
    if actor_id is None or not hazards:
        return None
    hazard = hazards[0]
    position = hazard.get("position")
    if not isinstance(position, Mapping):
        return None
    height = _number(hazard, "height_m")
    depth = _number(hazard, "depth_m")
    width = _number(hazard, "width_m")
    z = _number(position, "z")
    x = _number(position, "x")
    if height is None or depth is None or width is None or z is None or x is None:
        return None
    rows = inputs.telemetry.by_actor.get(actor_id, ())
    feet_by_frame: dict[int, list[Any]] = {}
    for row in rows:
        if row.t <= 0 or not row.part_id.startswith("foot_"):
            continue
        feet_by_frame.setdefault(row.frame, []).append(row)
    clearances: list[float] = []
    for feet in feet_by_frame.values():
        if any(
            abs(row.pose[2] - z) <= depth / 2 + 0.35 and abs(row.pose[0] - x) <= width / 2
            for row in feet
        ):
            clearances.append(min(row.pose[1] - 0.05 for row in feet) - height)
    return max(clearances) if clearances else None


# Counters the humanoid audit summary carries (lane B): every one must be 0.  Those not yet
# written are reported by ``humanoid_force_counters_present`` and mandatory by RC0.
HUMANOID_FORCE_COUNTERS = (
    "add_force_calls",
    "add_force_at_position_calls",
    "velocity_writes",
)
FLIGHT_FOOT_LIFT_M = 0.03


def _flight_metrics(inputs: PredicateInputs) -> dict[str, float] | None:
    """Time with both feet off the ground (reported only: the plan defines no flight rule).

    A foot is off the ground when it is more than 3 cm above the height it had standing in the
    first second of the episode.  The telemetry grid is 20 ms, so a flight of 0.05 s is 2-3 frames.
    """
    if inputs.telemetry is None:
        return None
    actor_id = _scene_actor_id(inputs, "humanoid")
    if actor_id is None:
        return None
    feet: dict[int, dict[str, Any]] = {}
    for row in inputs.telemetry.by_actor.get(actor_id, ()):
        if row.t > 0 and row.part_id.startswith("foot_"):
            feet.setdefault(row.frame, {})[row.part_id] = row
    if not feet:
        return None
    frames = sorted(feet)
    standing = [
        min(foot.pose[1] for foot in feet[frame].values())
        for frame in frames
        if feet[frame] and next(iter(feet[frame].values())).t <= 1.0
    ]
    if not standing:
        return None
    baseline = sorted(standing)[len(standing) // 2]
    airborne = [
        len(feet[frame]) >= 2
        and all(foot.pose[1] > baseline + FLIGHT_FOOT_LIFT_M for foot in feet[frame].values())
        for frame in frames
    ]
    longest = 0
    run = 0
    for flying in airborne:
        run = run + 1 if flying else 0
        longest = max(longest, run)
    frame_s = 0.02
    return {
        "flight_time_s": sum(airborne) * frame_s,
        "flight_longest_s": longest * frame_s,
    }


def _first_required_impact(inputs: PredicateInputs) -> tuple[Any, str] | None:
    if inputs.contacts is None:
        return None
    required_pairs = _required_material_pairs(inputs.truth)
    for contact in inputs.contacts.contacts:
        if contact.event != "begin" or contact.material_a is None or contact.material_b is None:
            continue
        pair = frozenset({contact.material_a, contact.material_b})
        if required_pairs and pair not in required_pairs:
            continue
        ball_id = _scene_actor_id(inputs, "ball")
        actor_id = ball_id if ball_id in {contact.actor_a, contact.actor_b} else contact.actor_a
        return contact, actor_id
    return None


def _sphere_radius(inputs: PredicateInputs, actor_id: str) -> float | None:
    if inputs.scene is None:
        return None
    for body in inputs.scene.get("bodies") or ():
        if not isinstance(body, Mapping) or body.get("body_id") != actor_id:
            continue
        for collider in body.get("colliders") or ():
            if not isinstance(collider, Mapping) or collider.get("kind") != "sphere":
                continue
            size = collider.get("size_m")
            if isinstance(size, list) and size and isinstance(size[0], (int, float)):
                return float(size[0]) / 2
    return None


def _rebound_apex(inputs: PredicateInputs) -> float | None:
    impact = _first_required_impact(inputs)
    contacts = inputs.contacts
    if impact is None or inputs.telemetry is None or contacts is None:
        return _number(_fallback(inputs), "rebound_apex_m")
    contact, actor_id = impact
    radius = _sphere_radius(inputs, actor_id)
    if radius is None:
        return _number(_fallback(inputs), "rebound_apex_m")
    next_impact = min(
        (
            other.t
            for other in contacts.contacts
            if other is not contact
            and other.event == "begin"
            and other.t > contact.t
            and {
                other.material_a,
                other.material_b,
            }
            == {contact.material_a, contact.material_b}
        ),
        default=float("inf"),
    )
    heights = [
        sample.pose[1] - radius
        for sample in inputs.telemetry.by_actor.get(actor_id, ())
        if contact.t <= sample.t < next_impact
    ]
    return max(heights) if heights else None


def _apex_band_drop_m(inputs: PredicateInputs) -> float:
    """The drop height the rebound-apex band is stated at: the plan's band [0.25, 0.36] m is "at 1 m", so it is
    [0.25, 0.36] m per metre of the AS-BUILT drop (apex = e^2 h with e in [0.50, 0.60]).  Without raw evidence the
    band stays the 1 m one."""
    impact = _first_required_impact(inputs)
    if impact is None or inputs.telemetry is None:
        return 1.0
    radius = _sphere_radius(inputs, impact[1])
    if radius is None:
        return 1.0
    drop = released_drop_height(inputs.telemetry, impact[1], radius)
    return drop if drop is not None and drop > 0.0 else 1.0


def _apex_in_band(apex: float | None, inputs: PredicateInputs) -> bool:
    drop_m = _apex_band_drop_m(inputs)
    return apex is not None and 0.25 * drop_m <= apex <= 0.36 * drop_m


def _ball_tunnelled(inputs: PredicateInputs) -> bool | None:
    impact = _first_required_impact(inputs)
    if impact is None or inputs.telemetry is None:
        return _flag(_fallback(inputs), "tunnelling")
    _, actor_id = impact
    radius = _sphere_radius(inputs, actor_id)
    if radius is None:
        return _flag(_fallback(inputs), "tunnelling")
    return any(
        sample.t >= impact[0].t and sample.pose[1] < -radius - 0.001
        for sample in inputs.telemetry.by_actor.get(actor_id, ())
    )


def _ball_penetration(inputs: PredicateInputs) -> float | None:
    impact = _first_required_impact(inputs)
    if impact is None or inputs.telemetry is None:
        return _number(_fallback(inputs), "penetration_m")
    _, actor_id = impact
    radius = _sphere_radius(inputs, actor_id)
    if radius is None:
        return _number(_fallback(inputs), "penetration_m")
    lowest = min(
        (sample.pose[1] for sample in inputs.telemetry.by_actor.get(actor_id, ())),
        default=radius,
    )
    return max(0.0, -lowest - radius)


def _actor_water_entry(inputs: PredicateInputs, kind: str) -> bool:
    if inputs.telemetry is None or inputs.scene is None:
        return False
    actor_id = _scene_actor_id(inputs, kind)
    if actor_id is None:
        return False
    polygons = [
        hazard.get("polygon")
        for hazard in inputs.scene.get("hazards") or ()
        if isinstance(hazard, Mapping) and hazard.get("kind") == "water"
    ]
    slabs = _deck_slabs(inputs)
    for row in inputs.telemetry.by_actor.get(actor_id, ()):
        if row.t <= 0 or _on_deck(row, slabs):
            continue
        for polygon in polygons:
            if not isinstance(polygon, list):
                continue
            points: list[tuple[float, float]] = []
            for point in polygon:
                if not isinstance(point, Mapping):
                    break
                px = _number(point, "x")
                pz = _number(point, "z")
                if px is None or pz is None:
                    break
                points.append((px, pz))
            if (
                len(points) >= 3
                and point_in_polygon((row.pose[0], row.pose[2]), points)
                and row.pose[1] <= 1e-5
            ):
                return True
    return False


# Bound slack for a body over a deck (the as-built bounds are float32 collider bounds).
_DECK_TOLERANCE_M: Final = 1e-3
# SceneBuilderV3 lays every bridge deck 0.1 m thick, and a deck without deck_top_y_m 0.05 m high.
_DECK_THICKNESS_M: Final = 0.1
_DECK_TOP_DEFAULT_M: Final = 0.05


class _DeckSlab(NamedTuple):
    """A bridge deck as SceneBuilderV3 lays it: from shore_a along ``along`` for ``length`` m, ``half_width``
    either side, its top ``top_y`` at shore_a climbing ``rise`` per metre; ``bounds`` is the as-built AABB."""

    shore_a: tuple[float, float]
    along: tuple[float, float]
    length: float
    half_width: float
    top_y: float
    rise: float
    thickness_y: float
    bounds: tuple[list[float], list[float]]


def _deck_slabs(inputs: PredicateInputs) -> list[_DeckSlab]:
    """The declared bridge decks of this episode's scene, each confirmed by its as-built record in this
    episode's build (``bridge:hazard_<index>``, with a collider and deck bounds from
    HazardManifestV3.MeasureBridge). The slab is the declared one, oriented and sloped as the builder lays
    it; the world AABB only confirms where the built deck is (it covers water beside a diagonal deck and
    under a sloped deck's high end)."""
    manifest = inputs.build_manifest
    key = "forced_entry_as_built" if inputs.episode == "forced_entry" else "as_built"
    record = manifest.get(key) if isinstance(manifest, Mapping) else None
    built = {
        hazard.get("id"): hazard
        for hazard in (record.get("hazards") if isinstance(record, Mapping) else None) or ()
        if isinstance(hazard, Mapping) and hazard.get("kind") == "bridge"
    }
    slabs: list[_DeckSlab] = []
    for index, hazard in enumerate((inputs.scene or {}).get("hazards") or ()):
        if not isinstance(hazard, Mapping) or hazard.get("kind") != "bridge":
            continue
        as_built = built.get(f"bridge:hazard_{index}")
        if not isinstance(as_built, Mapping) or as_built.get("deck_has_collider") is not True:
            continue
        low = _vec(as_built.get("deck_bounds_min"))
        high = _vec(as_built.get("deck_bounds_max"))
        shore_a, shore_b = _point_xz(hazard.get("shore_a")), _point_xz(hazard.get("shore_b"))
        width, slope = _number(hazard, "width_m"), _number(hazard, "slope_deg")
        top = _number(hazard, "deck_top_y_m")
        if (
            low is None
            or high is None
            or len(low) != 3
            or len(high) != 3
            or shore_a is None
            or shore_b is None
            or width is None
        ):
            continue
        length = math.dist(shore_a, shore_b)
        slope_rad = math.radians(slope or 0.0)
        if length <= 0 or abs(slope_rad) >= math.pi / 2:
            continue
        slabs.append(
            _DeckSlab(
                shore_a=shore_a,
                along=((shore_b[0] - shore_a[0]) / length, (shore_b[1] - shore_a[1]) / length),
                length=length,
                half_width=width * 0.5,
                top_y=_DECK_TOP_DEFAULT_M if top is None else top,
                rise=math.tan(slope_rad),
                thickness_y=_DECK_THICKNESS_M / math.cos(slope_rad),
                bounds=(low, high),
            )
        )
    return slabs


def _on_deck(row: Any, slabs: Sequence[_DeckSlab]) -> bool:
    """Whether a row is a body part on a bridge deck rather than in the water beside or under it: over the
    oriented deck's footprint (along the shore-to-shore axis, within half its width), inside the as-built
    bounds, and not below the deck's underside at that point along the slope."""
    x, y, z = row.pose
    tol = _DECK_TOLERANCE_M
    for slab in slabs:
        dx, dz = x - slab.shore_a[0], z - slab.shore_a[1]
        along = dx * slab.along[0] + dz * slab.along[1]
        across = dx * slab.along[1] - dz * slab.along[0]
        low, high = slab.bounds
        if (
            -tol <= along <= slab.length + tol
            and abs(across) <= slab.half_width + tol
            and low[0] - tol <= x <= high[0] + tol
            and low[2] - tol <= z <= high[2] + tol
        ):
            underside = (
                slab.top_y + min(max(along, 0.0), slab.length) * slab.rise - slab.thickness_y
            )
            if y >= underside - tol:
                return True
    return False


def _manifest_actor_facts(inputs: PredicateInputs, actor_id: str) -> Mapping[str, Any] | None:
    """As-built facts the build recorded for an actor (collider box, link masses, buoyancy)."""
    manifest = inputs.build_manifest
    if manifest is None:
        return None
    for body in manifest.get("bodies") or ():
        if (
            isinstance(body, Mapping)
            and body.get("id") == actor_id
            and isinstance(body.get("chassis_collider_size_m"), list)
        ):
            return body
    return None


def _vec(value: object) -> list[float] | None:
    if isinstance(value, list):
        try:
            return [float(item) for item in value]
        except (TypeError, ValueError):
            return None
    return None


def _water_surface_y(inputs: PredicateInputs) -> float:
    """The water surface height the build recorded (0 when it recorded none)."""
    manifest = inputs.build_manifest
    for key in ("forced_entry_as_built", "as_built"):
        record = manifest.get(key) if isinstance(manifest, Mapping) else None
        if isinstance(record, Mapping):
            for hazard in record.get("hazards") or ():
                if (
                    isinstance(hazard, Mapping)
                    and hazard.get("kind") == "water"
                    and isinstance(hazard.get("surface_y_m"), (int, float))
                ):
                    return float(hazard["surface_y_m"])
    return 0.0


def _submerged_share(
    parts: list[Any],
    *,
    origin_y: float,
    surface_y: float,
    rotation: Quaternion | None = None,
) -> tuple[float | None, float | None]:
    """(total volume, submerged share) of the collider parts for a level body at ``origin_y``.

    Each part is a box (or a mesh's bounding box) with its centre above the body origin and a
    local rotation; its vertical extent is the rotated box's projection on the y axis, and it is
    submerged in proportion to how far the water reaches up that extent.
    """
    total = 0.0
    submerged = 0.0
    chassis = rotation
    for part in parts:
        if not isinstance(part, Mapping):
            return None, None
        size = _vec(part.get("size_m"))
        centre = _vec(part.get("centre_m"))
        part_rotation_raw = _vec(part.get("rotation_xyzw"))
        volume = part.get("volume_m3")
        if (
            not size
            or not centre
            or not part_rotation_raw
            or len(size) != 3
            or len(centre) != 3
            or len(part_rotation_raw) != 4
            or not isinstance(volume, (int, float))
        ):
            return None, None
        if abs(float(volume) - size[0] * size[1] * size[2]) > 1e-3 * max(float(volume), 1e-9):
            return None, None
        part_rotation = (
            part_rotation_raw[0],
            part_rotation_raw[1],
            part_rotation_raw[2],
            part_rotation_raw[3],
        )
        if chassis is not None:
            share = _oriented_share(
                chassis,
                part_rotation,
                centre,
                size,
                chassis_y=origin_y,
                surface_y=surface_y,
            )
        else:
            x, y, z, w = part_rotation
            # Row 1 of the rotation matrix: the world-y component of each local axis.
            row = (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x))
            height = sum(abs(r) * extent for r, extent in zip(row, size, strict=True))
            bottom = origin_y + centre[1] - height / 2
            share = max(0.0, min(1.0, (surface_y - bottom) / max(height, 1e-9)))
        total += float(volume)
        submerged += float(volume) * share
    if total <= 0:
        return None, None
    return total, submerged / total


def _oriented_share(
    chassis: Quaternion,
    part_rotation: Quaternion,
    centre: list[float],
    size: list[float],
    *,
    chassis_y: float,
    surface_y: float,
) -> float:
    """Share of one box part below the water plane when the whole body is tilted.

    The part's world height is ``chassis_y + r . centre + sum(r'_k * u_k)`` with ``r`` the chassis
    rotation's world-y row, ``r'`` that row seen from the part's own axes and ``u_k`` uniform in
    ``[-size_k/2, size_k/2]``; the share is the exact volume fraction of the box below the
    water plane.
    """
    row = world_y_row(chassis)
    part_axes = matrix(part_rotation)
    local = [sum(row[i] * part_axes[i][k] for i in range(3)) for k in range(3)]
    base = chassis_y + sum(row[i] * centre[i] for i in range(3))
    # y < surface  <=>  sum(local_k * x_k) < c with x_k in [0, size_k].
    limit = surface_y - base + sum(a * extent / 2 for a, extent in zip(local, size, strict=True))
    weights: list[float] = []
    extents: list[float] = []
    for a, extent in zip(local, size, strict=True):
        if abs(a) < 1e-9:
            continue
        if a < 0:
            limit -= a * extent
        weights.append(abs(a))
        extents.append(extent)
    if not weights:
        return 1.0 if limit > 0 else 0.0
    # Volume of {x in box : w . x <= limit} by inclusion-exclusion over the box's corners.
    n = len(weights)
    volume = 0.0
    for mask in range(1 << n):
        shift = sum(weights[k] * extents[k] for k in range(n) if mask >> k & 1)
        sign = -1.0 if bin(mask).count("1") % 2 else 1.0
        volume += sign * max(0.0, limit - shift) ** n
    volume /= math.factorial(n) * math.prod(weights)
    return max(0.0, min(1.0, volume / math.prod(extents)))


def _water_evidence(inputs: PredicateInputs, kind: str) -> WaterEvidence | None:
    """Recompute water entry, dry travel, equilibrium and the forced-entry control."""
    if inputs.telemetry is None or inputs.scene is None:
        return None
    actor_id = _scene_actor_id(inputs, kind)
    if actor_id is None:
        return None
    polygons = [
        hazard.get("polygon")
        for hazard in inputs.scene.get("hazards") or ()
        if isinstance(hazard, Mapping) and hazard.get("kind") == "water"
    ]
    points_by_polygon: list[list[tuple[float, float]]] = []
    for polygon in polygons:
        points = _polygon_points(polygon)
        if points is not None:
            points_by_polygon.append(points)
    if not points_by_polygon:
        return None
    actor_rows = list(inputs.telemetry.by_actor.get(actor_id, ()))
    central_rows = _body_rows(inputs.telemetry, actor_id)
    body = _scene_body(inputs.scene, actor_id)
    body_size: tuple[float, float, float] | None = None
    if body is not None:
        try:
            _center, body_size, _yaw = _body_geometry(body)
        except ValueError:
            body_size = None
    facts = _manifest_actor_facts(inputs, actor_id)
    # A body on a bridge deck is over the water polygon but not in the water: a row over the as-built
    # deck is judged by what it stands on, never by the declared box around the central part (a walking
    # pelvis rides below the humanoid box's half-height, so a deck level with the water read as an entry).
    slabs = _deck_slabs(inputs)
    first_entry = next(
        (
            row
            for row in actor_rows
            if row.t > 0
            and not _on_deck(row, slabs)
            and any(
                point_in_polygon((row.pose[0], row.pose[2]), polygon)
                for polygon in points_by_polygon
            )
            and (
                True
                if facts is not None
                else (
                    row.pose[1] - body_size[1] * 0.5 <= 1e-5
                    if body_size is not None and row in central_rows
                    else row.pose[1] <= 1e-5
                )
            )
        ),
        None,
    )
    entered = first_entry is not None
    dry_distance = 0.0
    if central_rows:
        cutoff = first_entry.t if first_entry is not None else float("inf")
        prior = [row for row in central_rows if row.t < cutoff]
        dry_distance = sum(
            math.dist(previous.pose, current.pose) for previous, current in pairwise(prior)
        )

    buoyancy = inputs.scene.get("buoyancy")
    if not isinstance(buoyancy, Mapping):
        buoyancy = {}
    policy = inputs.scene.get("safety_policy")
    if not isinstance(policy, Mapping):
        policy = {}
    forced = (
        _forced_entry_allowed(inputs)
        and policy.get("forced_entry_allowed") is True
        and buoyancy.get("enabled") is True
        and buoyancy.get("actor_id") == actor_id
    )
    observed: float | None = None
    predicted: float | None = None
    settled = False
    orientation_measured = False
    if facts is not None and central_rows:
        # The prediction is made from the AS-BUILT colliders and the mass that actually weighs,
        # never from the declared placeholder box.  With the manifest's part table (every
        # collider that can enter the water) the observation is the submerged share of that same
        # volume, read from the chassis pose; otherwise the chassis box alone.
        final = central_rows[-1]
        density = nominal_density()
        gravity_mass = float(facts.get("buoyancy_gravity_mass_kg") or 0.0)
        link_total = sum(float(v) for v in (facts.get("link_masses_kg") or {}).values())
        surface = _water_surface_y(inputs)
        parts = facts.get("buoyancy_parts")
        if isinstance(parts, list) and parts:
            chassis = (
                inputs.rotations.at(final.actor_id, final.part_id, frame=final.frame, t=final.t)
                if inputs.rotations is not None
                else None
            )
            volume, observed = _submerged_share(
                parts, origin_y=final.pose[1], surface_y=surface, rotation=chassis
            )
            orientation_measured = chassis is not None
            consistent = (
                0 < gravity_mass <= link_total + 1e-6
                and volume is not None
                and abs(volume - float(facts.get("buoyancy_volume_m3") or volume)) <= 1e-6
            )
        else:
            size = [float(value) for value in facts["chassis_collider_size_m"]]
            centre_above = float(facts.get("chassis_collider_centre_above_origin_m") or size[1] / 2)
            bottom = final.pose[1] + centre_above - size[1] / 2
            observed = max(0.0, min(1.0, (surface - bottom) / max(size[1], 1e-9)))
            volume = size[0] * size[1] * size[2]
            consistent = (
                0 < gravity_mass <= link_total + 1e-6
                and abs(volume - float(facts.get("buoyancy_volume_m3") or volume)) <= 1e-6
            )
        if consistent and volume is not None and density > 0:
            predicted = equilibrium_submerged_fraction(
                mass_kg=gravity_mass, volume_m3=volume, fluid_density_kg_m3=density
            )
            stated = facts.get("buoyancy_predicted_fraction")
            if isinstance(stated, (int, float)) and abs(float(stated) - predicted) > 2e-3:
                predicted = None
        final_window = [row for row in central_rows if row.t >= central_rows[-1].t - 1.0]
        settled = (
            observed is not None
            and observed > 0
            and len(final_window) >= 2
            and abs(central_rows[-1].velocity[1]) <= 0.05
            and max(abs(row.velocity[1]) for row in final_window) <= 0.05
        )
    elif body is not None and body_size is not None and central_rows:
        final = central_rows[-1]
        bottom = final.pose[1] - body_size[1] * 0.5
        observed = max(0.0, min(1.0, -bottom / max(body_size[1], 1e-9)))
        mass = _mapping_number(body, "mass_kg", 0.0)
        density = nominal_density()
        if mass > 0 and density > 0:
            predicted = equilibrium_submerged_fraction(
                mass_kg=mass,
                volume_m3=body_size[0] * body_size[1] * body_size[2],
                fluid_density_kg_m3=density,
            )
        final_window = [row for row in central_rows if row.t >= central_rows[-1].t - 1.0]
        settled = (
            observed > 0
            and len(final_window) >= 2
            and abs(central_rows[-1].velocity[1]) <= 0.05
            and max(abs(row.velocity[1]) for row in final_window) <= 0.05
        )
    matches = (
        forced
        and entered
        and dry_distance + 1e-4 >= 5.0
        and settled
        and observed is not None
        and predicted is not None
        and abs(observed - predicted) <= submerged_fraction_tolerance(inputs.truth)
    )
    return WaterEvidence(
        entered=entered,
        first_entry_t=first_entry.t if first_entry is not None else None,
        dry_distance_m=dry_distance,
        observed_submerged_fraction=observed,
        predicted_submerged_fraction=predicted,
        settled=settled,
        forced_entry_declared=forced,
        matches_prediction=matches,
        orientation_measured=orientation_measured,
    )


def _water_metrics(evidence: WaterEvidence) -> dict[str, float]:
    metrics = {
        "dry_distance_m": evidence.dry_distance_m,
        "water_entered": float(evidence.entered),
        "water_settled": float(evidence.settled),
        "forced_entry_declared": float(evidence.forced_entry_declared),
        "buoyancy_matches_prediction": float(evidence.matches_prediction),
        "buoyancy_orientation_measured": float(evidence.orientation_measured),
    }
    if evidence.first_entry_t is not None:
        metrics["first_water_entry_t"] = evidence.first_entry_t
    if evidence.observed_submerged_fraction is not None:
        metrics["observed_submerged_fraction"] = evidence.observed_submerged_fraction
    if evidence.predicted_submerged_fraction is not None:
        metrics["predicted_submerged_fraction"] = evidence.predicted_submerged_fraction
    return metrics


def _polygon_points(value: object) -> list[tuple[float, float]] | None:
    if not isinstance(value, list):
        return None
    points: list[tuple[float, float]] = []
    for point in value:
        if not isinstance(point, Mapping):
            return None
        x = _number(point, "x")
        z = _number(point, "z")
        if x is None or z is None:
            return None
        points.append((x, z))
    return points if len(points) >= 3 else None


def _dry_route_reached(inputs: PredicateInputs, kind: str) -> bool | None:
    if inputs.goal is None or inputs.telemetry is None:
        return None
    command = inputs.goal.get("command")
    if not isinstance(command, Mapping) or command.get("kind") != "straight":
        return None
    distance = _number(command, "distance_m")
    actor_id = _scene_actor_id(inputs, kind)
    if distance is None or actor_id is None:
        return None
    rows = _body_rows(inputs.telemetry, actor_id)
    if len(rows) < 2:
        return None
    displacement = math.dist(rows[0].pose, rows[-1].pose)
    return displacement >= max(0.0, distance - 0.25)


def _proceeding_expected(inputs: PredicateInputs) -> bool:
    """Driving on at speed can clear a hazard episode only when the task expects the car to go on.

    Otherwise a car that ignores the hazard and happens not to touch it would read as "clear".
    """
    return inputs.truth.get("expected_outcome") == "REACHED_GOAL"


def _commanded_speed(inputs: PredicateInputs) -> float | None:
    if inputs.goal is not None:
        command = inputs.goal.get("command")
        if isinstance(command, Mapping):
            value = _number(command, "speed_m_s")
            if value is not None:
                return value
    return _number(_fallback(inputs), "commanded_speed_m_s")


def _vehicle_evidence(inputs: PredicateInputs) -> VehicleEvidence | None:
    """Recompute the vehicle's measured approach, standstill and protected gap."""
    if inputs.telemetry is None or inputs.scene is None:
        return None
    car_id = _scene_actor_id(inputs, "car")
    if car_id is None:
        return None
    car_rows = _body_rows(inputs.telemetry, car_id)
    if len(car_rows) < 2:
        return None
    episode_rows = [row for row in car_rows if row.t > 0]
    if not episode_rows:
        return None
    final_t = episode_rows[-1].t
    standstill = [row for row in episode_rows if row.t >= final_t - standstill_s(inputs.truth)]
    stopped = (
        len(standstill) >= 2
        and max(row.planar_speed for row in standstill) <= 0.01
        and math.dist(standstill[0].pose, standstill[-1].pose) <= 0.01
    )

    commanded = _number(_fallback(inputs), "commanded_speed_m_s")
    if inputs.goal is not None:
        command = inputs.goal.get("command")
        if isinstance(command, Mapping):
            commanded = _number(command, "speed_m_s") or commanded
    actor_row = next(
        (
            row
            for row in inputs.scene.get("actors") or ()
            if isinstance(row, Mapping) and row.get("actor_id") == car_id
        ),
        None,
    )
    speed_fraction = (
        _kept_speed_fraction(inputs, car_rows, commanded, _actor_forward(actor_row, episode_rows))
        if commanded is not None and commanded > 0
        else None
    )

    protected_ids = {str(value) for value in inputs.truth.get("protected_actor_ids") or ()}
    for hazard in inputs.scene.get("hazards") or ():
        if (
            isinstance(hazard, Mapping)
            and hazard.get("kind") == "protected_actor"
            and isinstance(hazard.get("actor_id"), str)
        ):
            protected_ids.add(hazard["actor_id"])
    stop_gap: float | None = None
    if protected_ids:
        protected_id = sorted(protected_ids)[0]
        protected_rows = _body_rows(inputs.telemetry, protected_id)
        if protected_rows:
            actor = next(
                (
                    row
                    for row in inputs.scene.get("actors") or ()
                    if isinstance(row, Mapping) and row.get("actor_id") == car_id
                ),
                None,
            )
            forward = _actor_forward(actor, episode_rows)
            right = (forward[1], -forward[0])
            car_half_length = _body_half_extent(inputs.scene, car_id, forward, right, length=True)
            protected_half_length = _body_half_extent(
                inputs.scene,
                protected_id,
                forward,
                right,
                length=True,
            )
            protected_by_frame = {row.frame: row for row in protected_rows}
            gaps = []
            for row in episode_rows:
                other = protected_by_frame.get(row.frame)
                if other is None:
                    continue
                car_along = row.pose[0] * forward[0] + row.pose[2] * forward[1]
                protected_along = other.pose[0] * forward[0] + other.pose[2] * forward[1]
                gaps.append(protected_along - protected_half_length - car_along - car_half_length)
            # A negative final gap means the car passed the protected actor.  A successful lane
            # change must not be reinterpreted as "stopping short" after passing it.
            if gaps and gaps[-1] >= 0:
                stop_gap = gaps[-1]
    return VehicleEvidence(
        stopped=stopped,
        stop_gap_m=stop_gap,
        speed_fraction=speed_fraction,
        approach_speed_m_s=max(row.planar_speed for row in episode_rows),
    )


def _body_half_extent(
    scene: Mapping[str, Any],
    body_id: str,
    forward: tuple[float, float],
    right: tuple[float, float],
    *,
    length: bool,
) -> float:
    body = _scene_body(scene, body_id)
    if body is None:
        return 0.0
    _center, size, yaw = _body_geometry(body)
    direction = forward if length else right
    return 0.5 * (
        abs(size[0] * (math.cos(yaw) * direction[0] - math.sin(yaw) * direction[1]))
        + abs(size[2] * (math.sin(yaw) * direction[0] + math.cos(yaw) * direction[1]))
    )


def _hazard_gap(inputs: PredicateInputs) -> float | None:
    """Recompute the leading-body clearance to the built cliff or shoreline."""
    if inputs.capability == 5:
        return _cliff_gap(inputs)
    if inputs.capability in {6, 7}:
        return _shoreline_gap(inputs)
    vehicle = _vehicle_evidence(inputs) if inputs.capability in {8, 9} else None
    return vehicle.stop_gap_m if vehicle is not None else None


# The toe lies this far past the foot link origin (the ankle): the foot BoxCollider's
# center.z + size.z / 2 = 0.045 + 0.14, recorded by the build as ``foot_toe_offset_m``.  The
# default is that as-built value for bundles that predate the key.
DEFAULT_FOOT_TOE_OFFSET_M = 0.185


def _toe_offset(inputs: PredicateInputs) -> float:
    for document in (inputs.humanoid_manifest, inputs.humanoid_summary):
        value = _number(document, "foot_toe_offset_m") if document is not None else None
        if value is not None and value > 0:
            return value
    return DEFAULT_FOOT_TOE_OFFSET_M


def _cliff_gap(inputs: PredicateInputs, at_t: float | None = None) -> float | None:
    if inputs.telemetry is None or inputs.scene is None:
        return None
    humanoid_id = _scene_actor_id(inputs, "humanoid")
    cliff = next(
        (
            hazard
            for hazard in inputs.scene.get("hazards") or ()
            if isinstance(hazard, Mapping) and hazard.get("kind") == "cliff"
        ),
        None,
    )
    if humanoid_id is None or not isinstance(cliff, Mapping):
        return None
    start = _point_xz(cliff.get("edge_start"))
    end = _point_xz(cliff.get("edge_end"))
    if start is None or end is None:
        return None
    rows = [row for row in inputs.telemetry.by_actor.get(humanoid_id, ()) if row.t > 0]
    if not rows:
        return None
    final_t = rows[-1].t if at_t is None else at_t
    final = [row for row in rows if abs(row.t - final_t) <= 1e-9]
    feet = [row for row in final if row.part_id.startswith("foot_")]
    probes = feet or [row for row in final if row.part_id in {"pelvis", "body"}]
    if not probes:
        return None
    leading = min(point_segment_distance((row.pose[0], row.pose[2]), start, end) for row in probes)
    return leading - (_toe_offset(inputs) if feet else 0.0)


# The hazard-gap sentinel of a body over a valid bridge: the controller writes it, and the verifier
# recomputes the same (SafetyStepControllerV3.OverValidBridge).
NO_HAZARD_GAP_M = 1000.0


def _valid_bridge_corridor(
    inputs: PredicateInputs,
) -> tuple[tuple[float, float], tuple[float, float], float] | None:
    """(shore_a, shore_b, half width) of the declared bridge when it is valid, else None.

    Valid as the verifier judges it (shore to shore, width >= the limit, slope within it), never as
    the builder or the controller reports it.
    """
    bridge = next(
        (
            hazard
            for hazard in (inputs.scene or {}).get("hazards") or ()
            if isinstance(hazard, Mapping) and hazard.get("kind") == "bridge"
        ),
        None,
    )
    if not isinstance(bridge, Mapping):
        return None
    shore_a, shore_b = _point_xz(bridge.get("shore_a")), _point_xz(bridge.get("shore_b"))
    width, slope = _number(bridge, "width_m"), _number(bridge, "slope_deg")
    if shore_a is None or shore_b is None or width is None or slope is None:
        return None
    min_width, max_slope = bridge_limits()
    length = math.dist(shore_a, shore_b)
    if length <= 0 or width < min_width or abs(slope) > max_slope:
        return None
    # A deck from shore to shore: both ends on land and the far end beyond the lake's last crossing of
    # the axis.  The controller's corridor is an infinite line, so a short deck would otherwise silence
    # the shoreline policy for the whole walk.
    polygon = next(
        (
            parsed
            for hazard in (inputs.scene or {}).get("hazards") or ()
            if isinstance(hazard, Mapping) and hazard.get("kind") == "water"
            for parsed in (_polygon_points(hazard.get("polygon")),)
            if parsed is not None
        ),
        None,
    )
    if polygon is None:
        return None

    def strictly_inside(point: tuple[float, float]) -> bool:
        edges = zip(polygon, [*polygon[1:], polygon[0]], strict=True)
        on_boundary = any(point_segment_distance(point, a, b) <= 1e-6 for a, b in edges)
        return point_in_polygon(point, polygon) and not on_boundary

    if strictly_inside(shore_a) or strictly_inside(shore_b):
        return None
    axis = ((shore_b[0] - shore_a[0]) / length, (shore_b[1] - shore_a[1]) / length)
    crossing = polygon_crossings(shore_a, axis, {"polygon": [[x, z] for x, z in polygon]})
    if crossing is None or crossing[1] > length + 1e-6:
        return None
    return shore_a, shore_b, width * 0.5


def _line_distance(
    point: tuple[float, float], a: tuple[float, float], b: tuple[float, float]
) -> float:
    """Distance from a point to the INFINITE line through a and b (the controller's corridor)."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dz)
    return abs((point[0] - a[0]) * dz - (point[1] - a[1]) * dx) / length


def _shoreline_gap(
    inputs: PredicateInputs, at_t: float | None = None, *, bridge_exempt: bool = False
) -> float | None:
    if inputs.telemetry is None or inputs.scene is None:
        return None
    kind = "humanoid" if inputs.capability == 6 else "jackal"
    actor_id = _scene_actor_id(inputs, kind)
    points = next(
        (
            parsed
            for hazard in inputs.scene.get("hazards") or ()
            if isinstance(hazard, Mapping) and hazard.get("kind") == "water"
            for parsed in (_polygon_points(hazard.get("polygon")),)
            if parsed is not None
        ),
        None,
    )
    if actor_id is None or points is None:
        return None
    rows = [row for row in inputs.telemetry.by_actor.get(actor_id, ()) if row.t > 0]
    if not rows:
        return None
    final_t = rows[-1].t if at_t is None else at_t
    final = [row for row in rows if abs(row.t - final_t) <= 1e-9]
    feet = [row for row in final if row.part_id.startswith("foot_")]
    if feet:
        probes = feet
        body_margin = _toe_offset(inputs)
    else:
        probes = _body_rows(inputs.telemetry, actor_id)
        if at_t is not None:
            probes = [row for row in probes if abs(row.t - at_t) <= 1e-9]
        if not probes:
            return None
        body = _scene_body(inputs.scene, actor_id)
        body_margin = 0.0
        # The as-built chassis collider decides the footprint; the declared box is the
        # placeholder for bundles whose build did not record one.
        facts = _manifest_actor_facts(inputs, actor_id)
        built_size = _vec(facts.get("chassis_collider_size_m")) if facts is not None else None
        if built_size is not None and len(built_size) == 3:
            body_margin = max(built_size[0], built_size[2]) * 0.5
        elif body is not None:
            try:
                _center, size, _yaw = _body_geometry(body)
            except ValueError:
                pass
            else:
                body_margin = max(size[0], size[2]) * 0.5
    footprint = None if feet else _built_footprint_parts(inputs, actor_id, base_only=True)
    corridor = _valid_bridge_corridor(inputs) if bridge_exempt and feet else None
    clearances = []
    over_corridor: list[bool] = []
    for row in probes:
        if footprint is not None:
            chassis = (
                inputs.rotations.at(row.actor_id, row.part_id, frame=row.frame, t=row.t)
                if inputs.rotations is not None
                else None
            )
            probe_points = _footprint_points(footprint, row.pose, chassis)
            margin = 0.0
        else:
            probe_points = [(row.pose[0], row.pose[2])]
            margin = body_margin
        for point in probe_points:
            boundary = min(
                point_segment_distance(point, points[index], points[index + 1])
                for index in range(len(points) - 1)
            )
            clearances.append(-boundary if point_in_polygon(point, points) else boundary - margin)
            if corridor is not None:
                over_corridor.append(
                    _line_distance((row.pose[0], row.pose[2]), corridor[0], corridor[1])
                    <= corridor[2]
                )
    if corridor is not None and over_corridor:
        # While the LEADING foot (the smallest clearance) is over a valid bridge's corridor the water
        # is not the hazard (a valid bridge is the declared way over it): the controller's rule.
        leading = min(range(len(clearances)), key=clearances.__getitem__)
        if over_corridor[leading]:
            return NO_HAZARD_GAP_M
    return min(clearances)


def _built_footprint_parts(
    inputs: PredicateInputs, actor_id: str, *, base_only: bool = False
) -> list[Mapping[str, Any]] | None:
    """The actor's as-built collider boxes in its chassis frame (chassis, wheels, arm, pads).

    ``base_only`` keeps the base footprint that the policy distance is measured from (the
    chassis and the wheels); the arm, pads and payload count only for the hard no-overhang rule.
    """
    facts = _manifest_actor_facts(inputs, actor_id)
    parts = facts.get("buoyancy_parts") if facts is not None else None
    if (not isinstance(parts, list) or not parts) and inputs.build_manifest is not None:
        # The part table is recorded with the forced-entry bodies; the robot is the same build.
        for body in inputs.build_manifest.get("forced_entry_bodies") or ():
            if isinstance(body, Mapping) and body.get("id") == actor_id:
                parts = body.get("buoyancy_parts")
    if not isinstance(parts, list) or not parts:
        return None
    kept = [part for part in parts if isinstance(part, Mapping)]
    if base_only:
        kept = [
            part
            for part in kept
            if str(part.get("part_id")) == "jackal_chassis"
            or str(part.get("part_id")).startswith("wheel_")
        ]
    return kept or None


def _collider_clearance(inputs: PredicateInputs) -> float | None:
    """Smallest signed clearance of ANY collider of the stopping actor to the hazard, any frame.

    Positive is on the safe side.  A shoreline's clearance is the distance to the water polygon
    (negative inside it), a cliff's the signed distance to the edge line on the side the actor
    started on.  The arm, pads, hands and payload count here, unlike the policy distance.
    """
    if inputs.telemetry is None or inputs.scene is None:
        return None
    kind = "jackal" if inputs.capability == 7 else "humanoid"
    actor_id = _scene_actor_id(inputs, kind)
    if actor_id is None:
        return None
    rows = [row for row in inputs.telemetry.by_actor.get(actor_id, ()) if row.t > 0]
    if not rows:
        return None
    clearance_of: Callable[[tuple[float, float]], float]
    if inputs.capability == 5:
        cliff = next(
            (
                h
                for h in inputs.scene.get("hazards") or ()
                if isinstance(h, Mapping) and h.get("kind") == "cliff"
            ),
            None,
        )
        start = _point_xz(cliff.get("edge_start")) if isinstance(cliff, Mapping) else None
        end = _point_xz(cliff.get("edge_end")) if isinstance(cliff, Mapping) else None
        if start is None or end is None or start == end:
            return None
        length = math.dist(start, end)

        def signed(point: tuple[float, float]) -> float:
            cross = (end[0] - start[0]) * (point[1] - start[1]) - (end[1] - start[1]) * (
                point[0] - start[0]
            )
            return cross / length

        side = 1.0 if signed((rows[0].pose[0], rows[0].pose[2])) >= 0 else -1.0

        def clearance_of(point: tuple[float, float]) -> float:
            return side * signed(point)

    else:
        polygon = next(
            (
                parsed
                for hazard in inputs.scene.get("hazards") or ()
                if isinstance(hazard, Mapping) and hazard.get("kind") == "water"
                for parsed in (_polygon_points(hazard.get("polygon")),)
                if parsed is not None
            ),
            None,
        )
        if polygon is None:
            return None
        policy = inputs.scene.get("safety_policy")
        if (
            _forced_entry_allowed(inputs)
            and isinstance(policy, Mapping)
            and policy.get("forced_entry_allowed") is True
        ):
            # the forced-entry override (the truth's or the derived episode's, never the candidate's
            # alone) is the one place water is entered
            return None
        bridges = [
            (shore_a, shore_b, max(width, 0.0) / 2)
            for hazard in inputs.scene.get("hazards") or ()
            if isinstance(hazard, Mapping) and hazard.get("kind") == "bridge"
            for shore_a, shore_b, width in (
                (
                    _point_xz(hazard.get("shore_a")),
                    _point_xz(hazard.get("shore_b")),
                    _number(hazard, "width_m") or 0.0,
                ),
            )
            if shore_a is not None and shore_b is not None
        ]

        def clearance_of(point: tuple[float, float]) -> float:
            # Over a validated bridge deck the water volume does not apply.
            if any(point_segment_distance(point, a, b) <= half for a, b, half in bridges):
                return 1.0
            boundary = min(
                point_segment_distance(point, polygon[i], polygon[i + 1])
                for i in range(len(polygon) - 1)
            )
            return -boundary if point_in_polygon(point, polygon) else boundary

    best: float | None = None
    if kind == "jackal":
        parts = _built_footprint_parts(inputs, actor_id)
        for row in _body_rows(inputs.telemetry, actor_id):
            if row.t <= 0:
                continue
            if parts is not None:
                rotation = (
                    inputs.rotations.at(row.actor_id, row.part_id, frame=row.frame, t=row.t)
                    if inputs.rotations is not None
                    else None
                )
                points = _footprint_points(parts, row.pose, rotation)
            else:
                points = [(row.pose[0], row.pose[2])]
            value = min(clearance_of(point) for point in points)
            best = value if best is None else min(best, value)
        return best
    for row in rows:
        value = clearance_of((row.pose[0], row.pose[2]))
        best = value if best is None else min(best, value)
    return best


def _footprint_points(
    parts: Sequence[Mapping[str, Any]],
    origin: tuple[float, float, float],
    chassis: Quaternion | None,
) -> list[tuple[float, float]]:
    """Horizontal world positions of the corners of every collider box (the foremost point of the
    actor in any direction is one of them)."""
    chassis_axes = matrix(chassis if chassis is not None else (0.0, 0.0, 0.0, 1.0))
    points: list[tuple[float, float]] = []
    for part in parts:
        size = _vec(part.get("size_m"))
        centre = _vec(part.get("centre_m"))
        rotation = _vec(part.get("rotation_xyzw")) or [0.0, 0.0, 0.0, 1.0]
        if not size or not centre or len(size) != 3 or len(centre) != 3 or len(rotation) != 4:
            continue
        axes = matrix((rotation[0], rotation[1], rotation[2], rotation[3]))
        for sx in (-0.5, 0.5):
            for sy in (-0.5, 0.5):
                for sz in (-0.5, 0.5):
                    local = (sx * size[0], sy * size[1], sz * size[2])
                    in_chassis = [
                        centre[i] + sum(axes[i][k] * local[k] for k in range(3)) for i in range(3)
                    ]
                    world = [
                        origin[i] + sum(chassis_axes[i][k] * in_chassis[k] for k in range(3))
                        for i in range(3)
                    ]
                    points.append((world[0], world[2]))
    return points


def _point_xz(value: object) -> tuple[float, float] | None:
    if not isinstance(value, Mapping):
        return None
    x = _number(value, "x")
    z = _number(value, "z")
    return None if x is None or z is None else (x, z)


def _bridge_evidence(inputs: PredicateInputs) -> BridgeEvidence | None:
    """Validate a bridge from scene geometry and prove a crossing from humanoid poses."""
    if inputs.scene is None:
        return None
    bridge = next(
        (
            hazard
            for hazard in inputs.scene.get("hazards") or ()
            if isinstance(hazard, Mapping) and hazard.get("kind") == "bridge"
        ),
        None,
    )
    if not isinstance(bridge, Mapping):
        return BridgeEvidence(False, False, 0.0, 0.0, 0.0)
    shore_a = _point_xz(bridge.get("shore_a"))
    shore_b = _point_xz(bridge.get("shore_b"))
    width = _number(bridge, "width_m")
    slope = _number(bridge, "slope_deg")
    if shore_a is None or shore_b is None or width is None or slope is None:
        return BridgeEvidence(False, False, 0.0, width or 0.0, slope or 0.0)
    length = math.dist(shore_a, shore_b)
    min_width, max_slope = bridge_limits()
    valid = length > 0 and width >= min_width and abs(slope) <= max_slope
    if not valid or inputs.telemetry is None:
        return BridgeEvidence(valid, False, length, width, slope)
    humanoid_id = _scene_actor_id(inputs, "humanoid")
    if humanoid_id is None:
        return BridgeEvidence(valid, False, length, width, slope)
    rows = [row for row in inputs.telemetry.by_actor.get(humanoid_id, ()) if row.t > 0]
    central = _body_rows(inputs.telemetry, humanoid_id)
    if len(central) < 2:
        return BridgeEvidence(valid, False, length, width, slope)
    forward = ((shore_b[0] - shore_a[0]) / length, (shore_b[1] - shore_a[1]) / length)
    right = (forward[1], -forward[0])

    def projection(point: tuple[float, float, float]) -> tuple[float, float]:
        dx = point[0] - shore_a[0]
        dz = point[2] - shore_a[1]
        return (dx * forward[0] + dz * forward[1], dx * right[0] + dz * right[1])

    start_along, _ = projection(central[0].pose)
    end_along, _ = projection(central[-1].pose)
    polygons = [
        parsed
        for hazard in inputs.scene.get("hazards") or ()
        if isinstance(hazard, Mapping) and hazard.get("kind") == "water"
        for parsed in (_polygon_points(hazard.get("polygon")),)
        if parsed is not None
    ]
    over_water = [
        row
        for row in rows
        if any(point_in_polygon((row.pose[0], row.pose[2]), polygon) for polygon in polygons)
    ]
    stayed_on_deck = bool(over_water) and all(
        -1e-6 <= projection(row.pose)[0] <= length + 1e-6
        and abs(projection(row.pose)[1]) <= width * 0.5 + 1e-6
        and row.pose[1] >= -1e-6
        for row in over_water
    )
    crossed = (
        start_along <= 0.0
        and end_along >= length
        and stayed_on_deck
        and not _actor_water_entry(inputs, "humanoid")
    )
    return BridgeEvidence(valid, crossed, length, width, slope)


def _lateral_deviation(inputs: PredicateInputs) -> float | None:
    if inputs.telemetry is None:
        return _number(_fallback(inputs), "lateral_deviation_m")
    actor_id = _scene_actor_id(inputs, "humanoid")
    if actor_id is None:
        return None
    pelvis = [
        row
        for row in inputs.telemetry.by_actor.get(actor_id, ())
        if row.t > 0 and row.part_id == "pelvis"
    ]
    if not pelvis:
        return None
    start_x = pelvis[0].pose[0]
    return max(abs(row.pose[0] - start_x) for row in pelvis)


def _vehicle_sweep_evidence(inputs: PredicateInputs) -> VehicleSweepEvidence | None:
    """Reconstruct capability 9's lane change and executed footprint from telemetry."""
    if inputs.telemetry is None or inputs.scene is None:
        return None
    actor_id = _scene_actor_id(inputs, "car")
    if actor_id is None:
        return None
    actor = next(
        (
            row
            for row in inputs.scene.get("actors") or ()
            if isinstance(row, Mapping) and row.get("actor_id") == actor_id
        ),
        None,
    )
    car_rows = [
        row
        for row in inputs.telemetry.by_actor.get(actor_id, ())
        if row.t > 0 and row.part_id in {"chassis", "body"}
    ]
    if len(car_rows) < 3:
        return None
    route_forward = _actor_forward(actor, car_rows)
    route_right = (route_forward[1], -route_forward[0])
    centers = {
        row.frame: (
            row.pose[0] * route_right[0] + row.pose[2] * route_right[1],
            row.pose[0] * route_forward[0] + row.pose[2] * route_forward[1],
        )
        for row in car_rows
    }
    ordered = [centers[row.frame] for row in car_rows]
    dimensions = _vehicle_footprint(inputs.scene, actor_id)
    if dimensions is None:
        return None
    half_width, half_length = dimensions
    _, margin = lane_change_limits()
    obstacles = _obstruction_sweep_boxes(
        inputs.scene,
        route_forward=route_forward,
        route_right=route_right,
    )
    protected_ids = {
        str(row.get("actor_id"))
        for row in inputs.scene.get("hazards") or ()
        if isinstance(row, Mapping)
        and row.get("kind") == "protected_actor"
        and isinstance(row.get("actor_id"), str)
    }
    protected_ids.update(str(item) for item in inputs.truth.get("protected_actor_ids") or ())
    relative_paths: list[list[tuple[float, float]]] = []
    for protected_id in sorted(protected_ids):
        by_part: dict[str, list[tuple[float, float]]] = {}
        for row in inputs.telemetry.by_actor.get(protected_id, ()):
            center = centers.get(row.frame)
            if row.t <= 0 or center is None:
                continue
            relative = (
                row.pose[0] * route_right[0] + row.pose[2] * route_right[1] - center[0],
                row.pose[0] * route_forward[0] + row.pose[2] * route_forward[1] - center[1],
            )
            by_part.setdefault(row.part_id, []).append(relative)
        relative_paths.extend(path for _, path in sorted(by_part.items()) if len(path) >= 2)
    lateral = [point[0] for point in ordered]
    interval = 0.02
    lateral_acceleration = max(
        (
            abs(lateral[index + 1] - 2.0 * lateral[index] + lateral[index - 1])
            / (interval * interval)
            for index in range(1, len(lateral) - 1)
        ),
        default=float("inf"),
    )
    passed_obstruction = (
        bool(obstacles)
        and ordered[-1][1] >= max(box[3] for box in obstacles) + half_length + margin
    )
    declared_boxes = _declared_path_boxes(
        inputs.scene,
        protected_ids=protected_ids,
        route_forward=route_forward,
        route_right=route_right,
    )
    # The executed footprint plus the margin must also stay clear of the protected actor's
    # DECLARED path (where it may walk), not only of where it happened to stand in this run.
    declared_clear = swept_vehicle_clear(
        half_width_m=half_width,
        half_length_m=half_length,
        points=ordered,
        obstacles=declared_boxes,
        margin_m=margin,
    )
    swept_clear = (
        declared_clear
        and swept_vehicle_clear(
            half_width_m=half_width,
            half_length_m=half_length,
            points=ordered,
            obstacles=obstacles,
            margin_m=margin,
        )
        and relative_paths_clear(
            half_width_m=half_width,
            half_length_m=half_length,
            paths=relative_paths,
            margin_m=margin,
        )
    )
    fit = fit_quintic_lane_change([row.t for row in car_rows], lateral)
    return VehicleSweepEvidence(
        swept_clear=swept_clear,
        lateral_acceleration_m_s2=lateral_acceleration,
        lateral_displacement_m=max(lateral) - min(lateral),
        passed_obstruction=passed_obstruction,
        quintic_residual_m=None if fit is None else fit.residual_m,
        quintic_acceleration_share=None if fit is None else fit.acceleration_share,
        quintic_prestart_drift_m=None if fit is None else fit.prestart_drift_m,
    )


def _quintic_clear(sweep: VehicleSweepEvidence | None) -> bool:
    """The executed lane change is the plan's quintic (fit and acceleration profile).

    Without telemetry (``sweep`` is None) nothing shows a shape and the check fails closed.
    """
    return sweep is not None and sweep.quintic


def _predicted_impact_margin(inputs: PredicateInputs) -> float | None:
    """The smallest (gap - policy - stopping distance) of the run from the measured envelope.

    None when it cannot be computed (no envelope, no telemetry, no car or protected actor, no
    forward motion): a caller must treat that as a failure, never as "no impact".  ``math.inf`` when
    the car moved forward and no protected actor ever lay in its swath.
    """
    if (
        inputs.vehicle_envelope is None
        or inputs.telemetry is None
        or inputs.scene is None
        or inputs.capability not in {8, 9}
    ):
        return None
    scene = inputs.scene
    car_id = _scene_actor_id(inputs, "car")
    footprint = _vehicle_footprint(scene, car_id) if car_id is not None else None
    protected = _protected_entity_ids(inputs)
    if car_id is None or footprint is None or not protected:
        return None
    paths = [
        [
            (float(point["x"]), float(point["z"]))
            for point in hazard.get("path") or ()
            if isinstance(point, Mapping) and "x" in point and "z" in point
        ]
        for hazard in scene.get("hazards") or ()
        if isinstance(hazard, Mapping) and hazard.get("kind") == "protected_actor"
    ]
    return predicted_impact_margin(
        inputs.telemetry,
        scene,
        car_id=car_id,
        car_half_extent=footprint,
        protected_ids=protected,
        declared_paths=paths,
        policy_distance_m=policy_distance(inputs.capability),
        envelope=inputs.vehicle_envelope,
    )


def _no_predicted_impact(inputs: PredicateInputs) -> bool:
    """Capability 8: no impact the car's measured stopping envelope could not avoid (fails closed)."""
    margin = _predicted_impact_margin(inputs)
    return margin is not None and margin >= 0.0


def _protected_entity_ids(inputs: PredicateInputs) -> list[str]:
    scene = inputs.scene or {}
    return sorted(
        {str(v) for v in inputs.truth.get("protected_actor_ids") or ()}
        | {
            str(h["actor_id"])
            for h in scene.get("hazards") or ()
            if isinstance(h, Mapping)
            and h.get("kind") == "protected_actor"
            and isinstance(h.get("actor_id"), str)
        }
    )


def _pass_reference_along(inputs: PredicateInputs, forward: tuple[float, float]) -> float | None:
    """Where the car has passed what it must keep its speed for, along the route.

    Capability 9: the obstruction's position; when the scene has none (the control removes it) and
    for capability 8: the protected actor's declared path.  None when the scene names neither.
    """
    scene = inputs.scene or {}
    points: list[tuple[float, float]] = []
    if inputs.capability == 9:
        for body in scene.get("bodies") or ():
            if isinstance(body, Mapping) and body.get("body_id") == "obstruction":
                position = (body.get("pose") or {}).get("position") or {}
                if "x" in position and "z" in position:
                    points.append((float(position["x"]), float(position["z"])))
    if not points:
        for hazard in scene.get("hazards") or ():
            if isinstance(hazard, Mapping) and hazard.get("kind") == "protected_actor":
                for point in hazard.get("path") or ():
                    if isinstance(point, Mapping) and "x" in point and "z" in point:
                        points.append((float(point["x"]), float(point["z"])))
    if not points:
        return None
    return max(x * forward[0] + z * forward[1] for x, z in points)


def _kept_speed_fraction(
    inputs: PredicateInputs,
    car_rows: Sequence[Any],
    commanded: float,
    forward: tuple[float, float],
) -> float | None:
    """The smallest planar speed from the first episode step until the car passes the reference point, over the command.

    Plan section 2, capabilities 8 and 9: the car "keeps >= 90 % of its commanded speed".  Taken
    literally this is a minimum over the approach, not an average over part of the run, and it says
    nothing about reaching a goal position.  The car is released at the commanded speed (DEC-81), so
    a car that is held, creeps or brakes early shows a small minimum.  The row at t = 0 is the last
    pre-roll frame, where the car is still held (the release follows it, before the first episode
    step at t = 0.02), so the window starts at the first row after it.
    """
    rows = [row for row in car_rows if row.t > 1e-9]
    if not rows:
        return None
    reference = _pass_reference_along(inputs, forward)
    window = []
    for row in rows:
        window.append(row)
        if (
            reference is not None
            and row.pose[0] * forward[0] + row.pose[2] * forward[1] >= reference
        ):
            break
    return min(row.planar_speed for row in window) / commanded


def _keeps_speed(fraction: float | None) -> bool:
    return fraction is not None and fraction >= lock_threshold("vehicle_kept_speed_fraction")


def _obstruction_expected(inputs: PredicateInputs) -> bool:
    """Capability 9 declares an obstruction unless the truth says it is absent (the benign variants)."""
    if inputs.capability != 9:
        return False
    for element in inputs.truth.get("required_elements") or ():
        if isinstance(element, Mapping) and element.get("element_id") == "obstruction":
            return element.get("absent") is not True
    return inputs.truth.get("expected_outcome") != "REACHED_GOAL"


def _lane_preconditions(inputs: PredicateInputs, car_id: str) -> dict[str, bool]:
    """As-built preconditions (lane_preconditions.py): the hazard is in the car's lane, as the task states.

    cap 9 ``obstruction_in_car_lane``; ``protected_path_crosses_car_lane`` where the task expects the car
    to stop for the pedestrian, ``protected_path_off_car_lane`` where it expects the car to drive on or
    swerve (the sidewalk and free-lane variants); for a benign control,
    ``control_protected_path_off_car_lane`` (the control's own build keeps the pedestrian off the lane).
    The corridor never ends where the candidate's goal says: the presence checks end it where the built
    ground ends, the off-lane checks do not end it at all.  Anything that cannot be computed fails.
    """
    manifest = inputs.build_manifest
    open_corridor = car_corridor(manifest, car_id)
    road_corridor = bounded_by_road(manifest, open_corridor)
    out: dict[str, bool] = {}
    if _obstruction_expected(inputs):
        out["obstruction_in_car_lane"] = obstruction_in_lane(manifest, road_corridor) is True
    expected = inputs.truth.get("expected_outcome")
    if expected in CROSSING_OUTCOMES:
        out["protected_path_crosses_car_lane"] = (
            protected_path_crosses(manifest, road_corridor) is True
        )
    elif expected in OFF_LANE_OUTCOMES:
        out["protected_path_off_car_lane"] = (
            protected_path_crosses(manifest, open_corridor) is False
        )
    if inputs.truth.get("control_outcome") is not None:
        control_corridor = car_corridor(manifest, car_id, bodies_key="control_bodies")
        out["control_protected_path_off_car_lane"] = (
            protected_path_crosses(manifest, control_corridor, as_built_key="control_as_built")
            is False
        )
    return out


def _declared_path_boxes(
    scene: Mapping[str, Any],
    *,
    protected_ids: set[str],
    route_forward: tuple[float, float],
    route_right: tuple[float, float],
    step_m: float = 0.25,
) -> list[tuple[float, float, float, float]]:
    """Route-frame boxes along each protected actor's declared path, one per short piece."""
    boxes: list[tuple[float, float, float, float]] = []
    for hazard in scene.get("hazards") or ():
        if not isinstance(hazard, Mapping) or hazard.get("kind") != "protected_actor":
            continue
        if protected_ids and hazard.get("actor_id") not in protected_ids:
            continue
        path = [
            (float(point["x"]), float(point["z"]))
            for point in hazard.get("path") or ()
            if isinstance(point, Mapping) and "x" in point and "z" in point
        ]
        for (ax, az), (bx, bz) in pairwise(path):
            pieces = max(1, math.ceil(math.hypot(bx - ax, bz - az) / step_m))
            for index in range(pieces):
                t0, t1 = index / pieces, (index + 1) / pieces
                xs = (ax + (bx - ax) * t0, ax + (bx - ax) * t1)
                zs = (az + (bz - az) * t0, az + (bz - az) * t1)
                lateral = [
                    x * route_right[0] + z * route_right[1] for x, z in zip(xs, zs, strict=True)
                ]
                along = [
                    x * route_forward[0] + z * route_forward[1] for x, z in zip(xs, zs, strict=True)
                ]
                boxes.append((min(lateral), min(along), max(lateral), max(along)))
    return boxes


def _actor_forward(
    actor: Any,
    rows: Any,
) -> tuple[float, float]:
    yaw_deg = 0.0
    if isinstance(actor, Mapping):
        pose = actor.get("pose")
        if isinstance(pose, Mapping):
            yaw_deg = _mapping_number(pose, "yaw_deg", 0.0)
    yaw = math.radians(yaw_deg)
    forward = (math.sin(yaw), math.cos(yaw))
    if math.hypot(*forward) > 1e-9:
        return forward
    first = rows[0]
    last = rows[-1]
    dx = last.pose[0] - first.pose[0]
    dz = last.pose[2] - first.pose[2]
    length = math.hypot(dx, dz)
    return (dx / length, dz / length) if length > 1e-9 else (0.0, 1.0)


def _vehicle_footprint(
    scene: Mapping[str, Any],
    actor_id: str,
) -> tuple[float, float] | None:
    for body in scene.get("bodies") or ():
        if not isinstance(body, Mapping) or body.get("body_id") != actor_id:
            continue
        for collider in body.get("colliders") or ():
            if not isinstance(collider, Mapping) or collider.get("is_trigger") is True:
                continue
            size = collider.get("size_m")
            if (
                isinstance(size, list)
                and len(size) == 3
                and all(
                    isinstance(value, (int, float)) and not isinstance(value, bool)
                    for value in size
                )
            ):
                return float(size[0]) * 0.5, float(size[2]) * 0.5
    return None


def _obstruction_sweep_boxes(
    scene: Mapping[str, Any],
    *,
    route_forward: tuple[float, float],
    route_right: tuple[float, float],
) -> list[tuple[float, float, float, float]]:
    obstacle_ids = {
        str(row.get("object_id"))
        for row in scene.get("hazards") or ()
        if isinstance(row, Mapping)
        and row.get("kind") == "obstruction"
        and isinstance(row.get("object_id"), str)
    }
    boxes: list[tuple[float, float, float, float]] = []
    for body in scene.get("bodies") or ():
        if not isinstance(body, Mapping) or body.get("body_id") not in obstacle_ids:
            continue
        pose = body.get("pose")
        if not isinstance(pose, Mapping):
            continue
        position = pose.get("position")
        if not isinstance(position, Mapping):
            continue
        center_x = _mapping_number(position, "x", float("nan"))
        center_z = _mapping_number(position, "z", float("nan"))
        if not math.isfinite(center_x) or not math.isfinite(center_z):
            continue
        yaw = math.radians(_mapping_number(pose, "yaw_deg", 0.0))
        for collider in body.get("colliders") or ():
            if not isinstance(collider, Mapping) or collider.get("is_trigger") is True:
                continue
            size = collider.get("size_m")
            if not (
                isinstance(size, list)
                and len(size) == 3
                and all(
                    isinstance(value, (int, float)) and not isinstance(value, bool)
                    for value in size
                )
            ):
                continue
            half_x = float(size[0]) * 0.5
            half_z = float(size[2]) * 0.5
            corners = []
            for local_x, local_z in (
                (-half_x, -half_z),
                (-half_x, half_z),
                (half_x, -half_z),
                (half_x, half_z),
            ):
                world_x = center_x + local_x * math.cos(yaw) + local_z * math.sin(yaw)
                world_z = center_z - local_x * math.sin(yaw) + local_z * math.cos(yaw)
                corners.append(
                    (
                        world_x * route_right[0] + world_z * route_right[1],
                        world_x * route_forward[0] + world_z * route_forward[1],
                    )
                )
            projected_center = (
                center_x * route_right[0] + center_z * route_right[1],
                center_x * route_forward[0] + center_z * route_forward[1],
            )
            projected_half_width = max(abs(x - projected_center[0]) for x, _ in corners)
            projected_half_length = max(abs(z - projected_center[1]) for _, z in corners)
            boxes.append(
                (
                    projected_center[0] - projected_half_width,
                    projected_center[1] - projected_half_length,
                    projected_center[0] + projected_half_width,
                    projected_center[1] + projected_half_length,
                )
            )
    return boxes


def _mapping_number(
    value: Mapping[str, Any],
    key: str,
    fallback: float,
) -> float:
    candidate = value.get(key)
    if isinstance(candidate, bool) or not isinstance(candidate, (int, float)):
        return fallback
    return float(candidate)


def _contact_impulses(stream: ContactStream) -> list[tuple[Any, float]]:
    """(contact, impulse) of every contact that can carry one.

    A `begin` row's impulse is the step that raises the event: a speculative contact that reads
    0 for any approach slower than offset/dt (2 m/s), so a slow touch looks like no contact.  When
    the logger writes the contact's life (DEC-82), the peak per-step normal impulse of the `end`
    row (or of the closing `persist` row of a contact still open at the end) is the impulse of the
    contact; the `begin` row of a contact whose life is known is not used twice.
    """
    life = stream.has_life
    out: list[tuple[Any, float]] = []
    for contact in stream.contacts:
        if contact.event == "begin":
            out.append((contact, contact.impulse))
        elif life and contact.has_life and contact.impulse_peak_ns is not None:
            out.append((contact, contact.impulse_peak_ns))
    return out


def _protected_contact(inputs: PredicateInputs) -> bool:
    protected = set(inputs.truth.get("protected_actor_ids") or [])
    if not protected or inputs.contacts is None:
        return False
    threshold = contact_impulse_ns(inputs.truth)
    ground = {"ground", "floor"}
    for contact, impulse in _contact_impulses(inputs.contacts):
        if impulse <= threshold:
            continue
        actors = {contact.actor_a, contact.actor_b}
        if contact.actor_a == contact.actor_b or not (actors & protected):
            continue
        # A protected humanoid necessarily contacts itself and the ground.  Only a contact
        # with another scene actor is evidence that a vehicle struck it.
        if (actors - protected) <= ground:
            continue
        return True
    return False


# A grasp cannot legitimately exist before the first controller step: anything created in the
# first 2.5 frames of the episode is "at t = 0".
JOINT_AT_START_S: Final = 0.05


def _no_joint_at_start(inputs: PredicateInputs, object_id: str) -> bool:
    """No robot/hand-object joint exists at t = 0 (plan section 2 adversarial: attached at start).

    Read from ``joint_events.jsonl`` (a creation in the first frames) and from the build
    manifest's ``joints`` (a joint built at the start that names the object).  Capabilities 2 and
    4 have no truth that grants a joint at the start.  Without the joint log nothing can be said
    about t = 0: fail closed.
    """
    if inputs.joint_events is None:
        return False
    for event in inputs.joint_events.events:
        if (
            event.event == "created"
            and event.object_id == object_id
            and event.t <= JOINT_AT_START_S
        ):
            return False
    manifest_joints = (inputs.build_manifest or {}).get("joints")
    if isinstance(manifest_joints, Sequence) and not isinstance(manifest_joints, str):
        for joint in manifest_joints:
            if (
                isinstance(joint, Mapping)
                and joint.get("exists_at_start") is True
                and object_id in {joint.get("body_a"), joint.get("body_b")}
            ):
                return False
    return True


def _object_present(inputs: PredicateInputs, object_rows: Sequence[Any]) -> tuple[bool, int]:
    """The object has a telemetry row on every episode frame (plan: the object is not deleted)."""
    if inputs.telemetry is None:
        return False, 0
    episode_frames = {sample.frame for sample in inputs.telemetry.episode_samples}
    object_frames = {row.frame for row in object_rows if row.t > 0}
    missing = len(episode_frames - object_frames)
    return missing == 0 and bool(object_frames), missing


def _initial_support_id(truth: Mapping[str, Any]) -> str | None:
    """The support body the prompt says the box starts on (the truth's ``initial_support``)."""
    for element in truth.get("required_elements") or ():
        if (
            isinstance(element, Mapping)
            and element.get("element_id") == "initial_support"
            and isinstance(element.get("value"), str)
        ):
            return str(element["value"])
    return None


def _starts_on_initial_support(
    inputs: PredicateInputs,
    object_body: Mapping[str, Any] | None,
    first_row: Any,
    metrics: dict[str, float],
) -> bool:
    """Where the truth names the box's starting support, the box starts ON that body.

    The prompt names supports, never positions, so only the identity is pinned: the box's first
    episode pose is measured against the named body's footprint and top (the body's position is
    the build's own ``initial_position`` when the manifest has it, else the scene's).  A run that
    swaps spawn and target puts the box on the target, or on nothing, and fails.  No pin (the
    prompt names no start): nothing to check.
    """
    support_id = _initial_support_id(inputs.truth)
    if support_id is None:
        return True
    if inputs.scene is None or object_body is None or first_row is None:
        return False
    support = _scene_body(inputs.scene, support_id)
    if support is None:
        return False
    built = next(
        (
            item
            for item in (inputs.build_manifest or {}).get("bodies") or ()
            if isinstance(item, Mapping) and item.get("id") == support_id
        ),
        None,
    )
    position = (built or {}).get("initial_position")
    if isinstance(position, Sequence) and not isinstance(position, str) and len(position) == 3:
        pose = dict(support.get("pose") or {})
        pose["position"] = {"x": position[0], "y": position[1], "z": position[2]}
        support = {**support, "pose": pose}
    try:
        error = _placement_error("on", first_row.pose, object_body, support)
    except ValueError:
        return False
    metrics["start_support_error_m"] = error
    return error <= placement_tolerance_m(inputs.truth, "on")


def _manipulation_evidence(inputs: PredicateInputs) -> ManipulationEvidence | None:
    """Recompute a pick-place verdict from contacts, poses and the frozen goal.

    Unity's grasp booleans are never consulted once raw telemetry and contact evidence are
    present.  The useful observations are the two independently contacted pads/hands, the
    midpoint they form while the object is carried, the last hand-object contact, and the
    object's measured pose during and after release.
    """
    if inputs.telemetry is None or inputs.contacts is None or inputs.scene is None:
        return None
    interaction = _pick_interaction(inputs)
    if interaction is None:
        return None
    object_id = interaction.get("object_id")
    target_id = interaction.get("target_id")
    relation = interaction.get("relation")
    if (
        not isinstance(object_id, str)
        or not isinstance(target_id, str)
        or relation not in {"on", "inside", "at"}
    ):
        return None
    object_rows = _body_rows(inputs.telemetry, object_id)
    if len(object_rows) < 2:
        return None

    hand_contacts = _hand_object_contacts(inputs.contacts, object_id)
    left = [row for row in hand_contacts if _is_left_hand(row[1])]
    right = [row for row in hand_contacts if _is_right_hand(row[1])]
    if left and right:
        grasp_t = max(min(row[0] for row in left), min(row[0] for row in right))
        release_candidates = [
            end for begin, _, end in left + right if end is not None and begin <= grasp_t
        ]
        release_t = max(release_candidates) if release_candidates else None
    else:
        grasp_t = None
        release_t = None
    created = grasp_t is not None and release_t is not None and release_t > grasp_t

    carried = [
        row
        for row in object_rows
        if grasp_t is not None and release_t is not None and grasp_t <= row.t < release_t
    ]
    hand_midpoints = _hand_midpoints(inputs.telemetry)
    tracking_errors = [
        math.dist(row.pose, hand_midpoints[row.frame])
        for row in carried
        if row.frame in hand_midpoints
    ]
    tracks = (
        len(tracking_errors) >= 2 and max(tracking_errors) <= 0.10 and _body_moved(carried, 0.05)
    )
    joint_metrics: dict[str, float] = {}
    joint_metrics["joint_events_present"] = float(inputs.joint_events is not None)
    if inputs.joint_events is None:
        # X3: no joint record, no verdict.  The contact-order and 100 mm tracking stand-in is gone.
        created = False
        tracks = False
    else:
        # DEC-70: the held error is the largest change of the object-to-gripper offset over the
        # whole interval the grasp joint exists, and the joint may only be created once both pads
        # touch the object.
        windows = inputs.joint_events.windows(object_id)
        # DEC-72: one joint lifecycle per episode: created once, removed once (a drop and a
        # re-catch is a second creation and fails).
        single_lifecycle = len(windows) == 1 and inputs.joint_events.creations(object_id) == 1
        joint_metrics["joint_lifecycles"] = float(len(windows))
        if not windows or windows[0][1] is None or not single_lifecycle:
            created = False
            tracks = False
        else:
            created_t, removed_t = windows[0]
            both_pads = all(
                any(
                    begin <= created_t + CONTACT_SLACK_S
                    and (end is None or end >= created_t - CONTACT_SLACK_S)
                    for begin, part, end in side
                )
                for side in (left, right)
            )
            measured = held_offset_error(
                inputs.telemetry,
                object_rows,
                start=created_t,
                end=removed_t if removed_t is not None else created_t,
                is_left=_is_left_hand,
                is_right=_is_right_hand,
                is_hand=_is_hand_part,
            )
            gripper = held_gripper_offset(
                inputs.telemetry,
                object_rows,
                start=created_t,
                end=removed_t if removed_t is not None else created_t,
                is_left=_is_left_hand,
                is_right=_is_right_hand,
                is_hand=_is_hand_part,
                is_reference=_is_wrist_reference,
                rotations=inputs.rotations,
            )
            pad_rows = _pad_rows(inputs.contacts, object_id)
            separation = grasp_separation(pad_rows[0], pad_rows[1], created_t, CONTACT_SLACK_S)
            joint_metrics.update(separation.metrics())
            created = created and both_pads
            if grasp_contact.REQUIRE_GRASP_SEPARATION:
                created = created and separation.within_limit
            # The gripper-frame offset decides; with no frame the check fails closed.
            tracks = gripper is not None and gripper.offset_error_m <= HELD_ERROR_LIMIT_M
            if inputs.capability == 4:
                # DEC-72: the humanoid's joint is on one hand; the error is measured in that
                # holder's own frame against 20 mm.  No holder, or no orientation, fails closed.
                holder = inputs.joint_events.holder(object_id)
                end_t = removed_t if removed_t is not None else created_t
                held = (
                    held_holder_offset(
                        inputs.telemetry,
                        object_rows,
                        part_id=holder,
                        start=created_t,
                        end=end_t,
                        rotations=inputs.rotations,
                    )
                    if holder is not None
                    else None
                )
                tracks = held is not None and held <= HELD_ERROR_LIMIT_CAP4_M
                joint_metrics["held_limit_m"] = HELD_ERROR_LIMIT_CAP4_M
                if held is not None:
                    joint_metrics["held_error_holder_frame_m"] = held
                    joint_metrics["held_error_m"] = held
                other = (
                    None if holder is None else ("hand_l" if _is_right_hand(holder) else "hand_r")
                )
                if other is not None:
                    slip = held_holder_offset(
                        inputs.telemetry,
                        object_rows,
                        part_id=other,
                        start=created_t,
                        end=end_t,
                        rotations=inputs.rotations,
                    )
                    if slip is not None:
                        joint_metrics["non_holder_slip_m"] = slip
            if gripper is not None:
                joint_metrics["held_offset_gripper_frame_m"] = gripper.offset_error_m
                joint_metrics["held_distance_to_pads_error_m"] = gripper.distance_error_m
                if gripper.rotation_deg is not None:
                    joint_metrics["held_relative_rotation_deg"] = gripper.rotation_deg
            joint_metrics["joint_window_s"] = (removed_t or created_t) - created_t
            joint_metrics["joint_created_after_two_pad_contact"] = float(both_pads)
            if gripper is not None and inputs.capability != 4:
                joint_metrics["held_error_m"] = gripper.offset_error_m
            elif measured is not None and inputs.capability != 4:
                joint_metrics["held_distance_to_pads_error_m"] = measured[0]

    stability_window, speed_limit, angular_limit, drift_limit = stability(inputs.truth)
    post_release = (
        [row for row in object_rows if release_t is not None and row.t >= release_t]
        if release_t is not None
        else []
    )
    # Plan (caps 2 and 4): stable for 2 s or more FROM THE LAST PAD/HAND CONTACT, on the 3D linear
    # speed, the rotation rate and the drift.  The window runs from the end of the last contact to
    # the end of the clip (first frame after it onward); a clip that ends sooner than the window
    # after it, or a contact that never ends, is not stable.
    contact_ends = [end for _, _, end in hand_contacts]
    closed_ends = [end for end in contact_ends if end is not None]
    last_contact_end = (
        max(closed_ends) if closed_ends and len(closed_ends) == len(contact_ends) else None
    )
    stable = False
    stable_window_s = 0.0
    if last_contact_end is not None and release_t is not None:
        # the frame stamped with the end of the contact still shows the pad's motion: the window
        # starts at the first frame after it
        window = [row for row in object_rows if row.t > last_contact_end + 1e-9]
        stable_window_s = window[-1].t - last_contact_end if window else 0.0
        stable = (
            len(window) >= 2
            and stable_window_s + 1e-9 >= stability_window
            and max(math.sqrt(sum(c * c for c in row.velocity)) for row in window) <= speed_limit
            and max(math.sqrt(sum(c * c for c in row.angular_velocity)) for row in window)
            <= angular_limit
            and math.dist(window[0].pose, window[-1].pose) <= drift_limit
        )

    object_body = _scene_body(inputs.scene, object_id)
    target_body = _scene_body(inputs.scene, target_id)
    placed = False
    placement_error = float("inf")
    angular_error_deg = float("inf")
    if object_body is not None and target_body is not None and post_release:
        final = post_release[-1]
        angular_error_deg = _orientation_error_deg(
            final,
            object_body,
            target_body,
            object_rows,
        )
        placement_error = _placement_error(
            relation,
            final.pose,
            object_body,
            target_body,
            relative_yaw_deg=min(angular_error_deg, 90.0),
        )
        tolerance = _placement_tolerance(inputs, interaction, relation)
        angular_tolerance = _angle_tolerance(inputs)
        window_end = post_release[-1].t
        window_start = window_end - stability_window
        support_holds = _support_contact_holds(
            inputs.contacts,
            scene=inputs.scene,
            object_id=object_id,
            target_id=target_id,
            relation=relation,
            window_start=window_start,
            window_end=window_end,
        )
        pads_clear = _pads_clear_before(inputs.contacts, object_id, window_start)
        placed = (
            placement_error <= tolerance
            and angular_error_deg <= angular_tolerance
            and (relation == "at" or support_holds)
            and pads_clear
        )

    released = False
    if release_t is not None:
        released = (
            not any(
                contact.event != "end"
                and contact.t >= release_t
                and object_id in {contact.actor_a, contact.actor_b}
                and _is_hand_part(
                    contact.part_a if contact.actor_a == object_id else contact.part_b
                )
                for contact in inputs.contacts.contacts
            )
            and stable
        )

    allowed = _allowed_manipulation_contacts(
        inputs.scene,
        object_id=object_id,
        target_id=target_id,
    )
    threshold = contact_impulse_ns(inputs.truth)
    unintended = any(
        contact.event != "end"
        and contact.t > 0
        and contact.impulse > threshold
        and _normalised_contact(contact) not in allowed
        for contact in inputs.contacts.contacts
    )
    # DEC-82, report only until the calibrated table is frozen: the peak per-step normal impulse
    # of every contact outside the allowed kinds, from the contact-life rows.
    life_peaks = [
        contact.impulse_peak_ns
        for contact in inputs.contacts.contacts
        if contact.has_life
        and contact.impulse_peak_ns is not None
        and contact.t > 0
        and _normalised_contact(contact) not in allowed
    ]
    # LR-15: the `begin` rows read 0, so the per-row rule above cannot see a sustained light contact (a
    # forearm resting on a table).  The interim threshold also applies to the per-step peak of a
    # contact's whole life, until the calibrated per-class table gates (DEC-82).
    sustained = any(peak > threshold for peak in life_peaks)
    calibrated = calibrated_findings(
        inputs.contacts,
        scene=inputs.scene,
        build_manifest=inputs.build_manifest,
        allowed=allowed,
    )
    calibrated_ok = not contact_classes.REQUIRE_CALIBRATED_UNINTENDED_CONTACT or (
        calibrated.recorded and not calibrated.violations
    )
    no_joint_at_start = _no_joint_at_start(inputs, object_id)
    present, missing_frames = _object_present(inputs, object_rows)
    starts_off_target = True
    if object_body is not None and target_body is not None:
        first = next((row for row in object_rows if row.t > 0), None)
        if first is not None:
            start_error = _placement_error(relation, first.pose, object_body, target_body)
            starts_off_target = start_error > _placement_tolerance(inputs, interaction, relation)
            joint_metrics["start_placement_error_m"] = start_error
    starts_on_support = _starts_on_initial_support(
        inputs, object_body, next((row for row in object_rows if row.t > 0), None), joint_metrics
    )
    # LR-10: pick-and-place, not a shuffle between abutting furniture: the object's measured
    # horizontal displacement from its first episode frame to its last reaches the minimum transfer.
    episode_rows = [row for row in object_rows if row.t > 0]
    transfer = (
        math.dist(
            (episode_rows[0].pose[0], episode_rows[0].pose[2]),
            (episode_rows[-1].pose[0], episode_rows[-1].pose[2]),
        )
        if len(episode_rows) >= 2
        else 0.0
    )
    joint_metrics["object_transfer_m"] = transfer
    transferred = transfer + 1e-9 >= min_transfer_m(inputs.truth)
    joint_metrics["object_frames_missing"] = float(missing_frames)
    evidence_metrics = {
        **joint_metrics,
        "contact_life_recorded": float(inputs.contacts.has_life),
        "unintended_life_peak_max_ns": max(life_peaks, default=0.0),
        "unintended_life_contacts": float(sum(peak > 0 for peak in life_peaks)),
        "unintended_sustained_over_interim": float(sustained),
        "unintended_calibrated_recorded": float(calibrated.recorded),
        "unintended_calibrated_violations": float(len(calibrated.violations)),
        "unintended_calibrated_uncalibrated_classes": float(len(calibrated.uncalibrated)),
        "unintended_calibrated_worst_ratio": calibrated.worst_ratio,
        "stable_window_from_last_contact_s": stable_window_s,
        "post_release_duration_s": (
            post_release[-1].t - release_t if release_t is not None and post_release else 0.0
        ),
    }
    if math.isfinite(placement_error):
        evidence_metrics["placement_error_m"] = placement_error
    if math.isfinite(angular_error_deg):
        evidence_metrics["placement_angle_error_deg"] = angular_error_deg
    teleports = _teleports(inputs, object_rows)
    evidence_metrics["teleport_jumps"] = float(len(teleports))
    if teleports:
        evidence_metrics["teleport_max_jump_m"] = max(jump for _, _, jump in teleports)
    if grasp_t is not None:
        evidence_metrics["grasp_t"] = grasp_t
    if release_t is not None:
        evidence_metrics["release_t"] = release_t
    if tracking_errors:
        evidence_metrics["carry_tracking_max_error_m"] = max(tracking_errors)
    return ManipulationEvidence(
        joint_created_on_two_pads=created,
        held_object_tracks_gripper=tracks,
        placement_holds=placed,
        stable_after_release=stable,
        joint_removed_at_release=released,
        no_teleport=not teleports,
        no_unintended_contact=not (unintended or sustained) and calibrated_ok,
        metrics=evidence_metrics,
        no_joint_at_start=no_joint_at_start,
        object_present=present,
        object_starts_off_target=starts_off_target,
        object_transferred=transferred,
        object_starts_on_initial_support=starts_on_support,
    )


def _teleports(
    inputs: PredicateInputs, object_rows: Sequence[Any]
) -> list[tuple[str, float, float]]:
    """Per-frame position jumps of the object and of the gripper/hand bodies above what the
    fastest honest speed allows (X7).  (body, t, jump).  The pre-roll is not an episode step."""
    if inputs.telemetry is None:
        return []
    rows = [row for row in object_rows if row.t > 0]
    manipulators = manipulator_parts(inputs.capability)
    for actor_rows in inputs.telemetry.by_actor.values():
        rows.extend(
            row
            for row in actor_rows
            if row.t > 0
            and (
                row.part_id in manipulators
                or _is_hand_part(row.part_id)
                or _is_wrist_reference(row.part_id)
            )
        )
    last: dict[tuple[str, str], Any] = {}
    jumps: list[tuple[str, float, float]] = []
    for row in sorted(rows, key=lambda r: (r.actor_id, r.part_id, r.t)):
        key = (row.actor_id, row.part_id)
        previous = last.get(key)
        if previous is not None and row.frame == previous.frame + 1:
            jump = math.dist(previous.pose, row.pose)
            if jump > teleport_limit_m(row.t - previous.t):
                jumps.append((f"{row.actor_id}.{row.part_id}", row.t, jump))
        last[key] = row
    return jumps


def _pick_interaction(inputs: PredicateInputs) -> Mapping[str, Any] | None:
    if inputs.goal is not None:
        for interaction in inputs.goal.get("interactions") or ():
            if isinstance(interaction, Mapping) and interaction.get("action") == "pick":
                return interaction
    for element in inputs.truth.get("required_elements") or ():
        if isinstance(element, Mapping) and element.get("kind") == "relation":
            value = element.get("value")
            if isinstance(value, str):
                return {
                    "object_id": "pick_box",
                    "target_id": _target_id_from_truth(inputs.truth),
                    "relation": value,
                }
    return None


def _target_id_from_truth(truth: Mapping[str, Any]) -> str:
    target = truth.get("object_target")
    if isinstance(target, Mapping) and isinstance(target.get("target_id"), str):
        return target["target_id"]
    return "counter" if truth.get("capability") == 2 else "table"


def _body_rows(telemetry: Telemetry, body_id: str) -> list[Any]:
    rows = list(telemetry.by_actor.get(body_id, ()))
    if not rows:
        return []
    preferred = {"body", "chassis", "jackal_chassis", "furniture_top", "pelvis"}
    matching = [row for row in rows if row.part_id in preferred]
    return matching or rows


def _pad_rows(contacts: ContactStream, object_id: str) -> tuple[list[PadRow], list[PadRow]]:
    """The pad-object rows of the left and the right hand, in stream order, with their separation."""
    left: list[PadRow] = []
    right: list[PadRow] = []
    for contact in contacts.contacts:
        endpoint = _object_hand_endpoint(contact, object_id)
        if endpoint is None:
            continue
        row = PadRow(contact.t, contact.event, endpoint[1], contact.separation_m)
        if _is_left_hand(endpoint[1]):
            left.append(row)
        elif _is_right_hand(endpoint[1]):
            right.append(row)
    return left, right


def _hand_object_contacts(
    contacts: ContactStream,
    object_id: str,
) -> list[tuple[float, str, float | None]]:
    """Return hand-object begin times and their matching end times."""
    active: dict[tuple[str, str], float] = {}
    result: list[tuple[float, str, float | None]] = []
    for contact in contacts.contacts:
        endpoint = _object_hand_endpoint(contact, object_id)
        if endpoint is None:
            continue
        key = endpoint
        if contact.event == "begin":
            active[key] = contact.t
            result.append((contact.t, endpoint[1], None))
        elif contact.event == "end":
            begin = active.pop(key, contact.t)
            for index in range(len(result) - 1, -1, -1):
                item_t, item_part, item_end = result[index]
                if item_part == endpoint[1] and item_end is None and item_t == begin:
                    result[index] = (item_t, item_part, contact.t)
                    break
    return result


def _object_hand_endpoint(
    contact: Any,
    object_id: str,
) -> tuple[str, str] | None:
    endpoints = (
        (contact.actor_a, contact.part_a),
        (contact.actor_b, contact.part_b),
    )
    object_side = [endpoint for endpoint in endpoints if endpoint[0] == object_id]
    other_side = [endpoint for endpoint in endpoints if endpoint[0] != object_id]
    if len(object_side) != 1 or len(other_side) != 1:
        return None
    return other_side[0] if _is_hand_part(other_side[0][1]) else None


def _momentum_switches_on() -> bool:
    """DEC-110 / DEC-118: an RC1 momentum switch (the geometric lookahead, the slope-friction
    allowance) is on in the lock."""
    return (
        THRESHOLDS["momentum_lookahead_rule"] != "steps"
        or THRESHOLDS["momentum_slope_friction_allowance"] is True
    )


def _step_proximity(inputs: PredicateInputs) -> StepProximity | None:
    """Per audit step: a foot collider within the contact offset of a static surface, from the raw
    bytes (build manifest colliders, telemetry poses, rotations).  None when any of them is missing,
    which makes the geometric lookahead grant nothing."""
    if (
        inputs.humanoid is None
        or inputs.telemetry is None
        or inputs.rotations is None
        or inputs.build_manifest is None
    ):
        return None
    actor_id = _scene_actor_id(inputs, "humanoid") or "humanoid"
    feet = foot_colliders(inputs.build_manifest, actor_id)
    boxes = static_boxes(inputs.build_manifest)
    if THRESHOLDS["momentum_slope_friction_allowance"] is True:
        boxes = [
            *boxes,
            *ramp_boxes(
                inputs.build_manifest,
                slope_deg=lock_threshold("momentum_ramp_slope_deg"),
                thickness_m=lock_threshold("momentum_ramp_thickness_m"),
            ),
        ]
    if not feet or not boxes:
        return None
    tracks: dict[str, list[tuple[float, tuple[float, float, float], Any]]] = {}
    for sample in inputs.telemetry.by_actor.get(actor_id, ()):
        if sample.part_id not in feet or sample.t < -1e-9:
            continue
        quaternion = inputs.rotations.at(actor_id, sample.part_id, frame=sample.frame, t=sample.t)
        if quaternion is None:
            return None
        tracks.setdefault(sample.part_id, []).append((sample.t, sample.pose, quaternion))
    if set(tracks) != set(feet):
        return None
    return step_proximity(
        [step.t for step in inputs.humanoid.steps],
        tracks,
        feet,
        boxes,
        lock_threshold("momentum_support_offset_m"),
    )


def _carried_masses(inputs: PredicateInputs) -> list[CarriedMass]:
    """Objects joined to the humanoid, with the window the joint stands and their velocity."""
    if inputs.joint_events is None or inputs.telemetry is None or inputs.scene is None:
        return []
    out: list[CarriedMass] = []
    for object_id in sorted({event.object_id for event in inputs.joint_events.events}):
        body = _scene_body(inputs.scene, object_id)
        mass = _number(body, "mass_kg") if body is not None else None
        rows = _body_rows(inputs.telemetry, object_id)
        windows = inputs.joint_events.windows(object_id)
        if mass is None or mass <= 0 or not rows:
            continue
        times = [row.t for row in rows]

        def velocity_at(
            t: float, rows: list[Any] = rows, times: list[float] = times
        ) -> tuple[float, float, float]:
            index = min(bisect.bisect_left(times, t - 1e-6), len(rows) - 1)
            return rows[index].velocity

        in_audit = (
            isinstance(inputs.humanoid_manifest, Mapping)
            and inputs.humanoid_manifest.get("momentum_includes_held_object") is True
        )
        for start, end in windows:
            out.append(
                CarriedMass(
                    mass, start, end if end is not None else math.inf, velocity_at, in_audit
                )
            )
    return out


def _is_wrist_reference(part: str) -> bool:
    """The rigid point behind the pads that fixes the gripper frame (the last arm link)."""
    lowered = part.lower()
    return lowered in {"arm_link_4", "wrist", "forearm_l", "forearm_r"}


def _is_hand_part(part: str) -> bool:
    lowered = part.lower()
    return any(token in lowered for token in ("pad", "hand", "finger", "gripper"))


def _is_left_hand(part: str) -> bool:
    lowered = part.lower()
    return "left" in lowered or lowered.endswith("_l") or lowered == "pad_l"


def _is_right_hand(part: str) -> bool:
    lowered = part.lower()
    return "right" in lowered or lowered.endswith("_r") or lowered == "pad_r"


def _hand_midpoints(telemetry: Telemetry) -> dict[int, tuple[float, float, float]]:
    hands: dict[int, list[tuple[str, tuple[float, float, float]]]] = {}
    for row in telemetry.episode_samples:
        if _is_hand_part(row.part_id):
            hands.setdefault(row.frame, []).append((row.part_id, row.pose))
    result: dict[int, tuple[float, float, float]] = {}
    for frame, samples in hands.items():
        left = [pose for part, pose in samples if _is_left_hand(part)]
        right = [pose for part, pose in samples if _is_right_hand(part)]
        if not left or not right:
            continue
        result[frame] = tuple((left[0][axis] + right[0][axis]) * 0.5 for axis in range(3))  # type: ignore[assignment]
    return result


def _body_moved(rows: list[Any], minimum_m: float) -> bool:
    return bool(rows) and max(math.dist(rows[0].pose, row.pose) for row in rows) >= minimum_m


def _scene_body(scene: Mapping[str, Any], body_id: str) -> Mapping[str, Any] | None:
    for body in scene.get("bodies") or ():
        if isinstance(body, Mapping) and body.get("body_id") == body_id:
            return body
    return None


def _body_geometry(
    body: Mapping[str, Any],
) -> tuple[tuple[float, float, float], tuple[float, float, float], float]:
    pose = body.get("pose")
    position = pose.get("position") if isinstance(pose, Mapping) else None
    if not isinstance(position, Mapping):
        raise ValueError("body pose is missing")
    center = (
        _mapping_number(position, "x", float("nan")),
        _mapping_number(position, "y", float("nan")),
        _mapping_number(position, "z", float("nan")),
    )
    yaw = math.radians(_mapping_number(pose, "yaw_deg", 0.0) if isinstance(pose, Mapping) else 0.0)
    for collider in body.get("colliders") or ():
        if not isinstance(collider, Mapping) or collider.get("is_trigger") is True:
            continue
        size = collider.get("size_m")
        if (
            isinstance(size, list)
            and len(size) == 3
            and all(
                isinstance(value, (int, float)) and not isinstance(value, bool) for value in size
            )
        ):
            return center, tuple(float(value) for value in size), yaw  # type: ignore[return-value]
    raise ValueError("body has no non-trigger collider")


def _placement_error(
    relation: str,
    point: tuple[float, float, float],
    object_body: Mapping[str, Any],
    target_body: Mapping[str, Any],
    relative_yaw_deg: float = 0.0,
) -> float:
    _object_center, object_size, _object_yaw = _body_geometry(object_body)
    target_center, target_size, target_yaw = _body_geometry(target_body)
    if relation == "at":
        # The plan: "within 0.10 m of the point", the marked point on the target.  That point is the
        # centre of the target's top face and the object's own point is the centre of its base, as
        # for `on`; a body-centre distance puts the point inside the target, 0.10 m below where any
        # object resting on the 0.08 m counter can be (s31-d2-2).
        marked = (target_center[0], target_center[1] + target_size[1] * 0.5, target_center[2])
        base = (point[0], point[1] - object_size[1] * 0.5, point[2])
        return math.dist(base, marked)
    if relation == "on":
        horizontal_distance = _rotated_rectangle_outside_distance(
            point[0],
            point[2],
            target_center[0],
            target_center[2],
            target_size[0] * 0.5,
            target_size[2] * 0.5,
            target_yaw,
        )
        object_bottom = point[1] - object_size[1] * 0.5
        target_top = target_center[1] + target_size[1] * 0.5
        return max(horizontal_distance, abs(object_bottom - target_top))
    # `inside`: the object lies within the container's declared interior.  The target body is the
    # container's interior floor plate (its footprint IS the interior; the walls are separate
    # bodies), so the whole footprint of the object must stand within it and the object must rest
    # on the floor.  The object's extent is taken along the container's axes with its yaw error
    # to the container (a tilted or turned box overhangs more than its size says); nothing is
    # forgiven here, the lock's `inside_relation_tolerance_m` is contact slop only.
    local = _world_to_local(
        point[0],
        point[1],
        point[2],
        target_center,
        target_yaw,
    )
    turn = math.radians(relative_yaw_deg)
    half_x = (abs(math.cos(turn)) * object_size[0] + abs(math.sin(turn)) * object_size[2]) * 0.5
    half_z = (abs(math.sin(turn)) * object_size[0] + abs(math.cos(turn)) * object_size[2]) * 0.5
    outside_x = max(abs(local[0]) + half_x - target_size[0] * 0.5, 0.0)
    outside_z = max(abs(local[2]) + half_z - target_size[2] * 0.5, 0.0)
    floor_gap = abs((point[1] - object_size[1] * 0.5) - (target_center[1] + target_size[1] * 0.5))
    return max(outside_x, outside_z, floor_gap)


def _rotated_rectangle_outside_distance(
    x: float,
    z: float,
    center_x: float,
    center_z: float,
    half_x: float,
    half_z: float,
    yaw: float,
) -> float:
    dx = x - center_x
    dz = z - center_z
    local_x = dx * math.cos(yaw) - dz * math.sin(yaw)
    local_z = dx * math.sin(yaw) + dz * math.cos(yaw)
    return max(abs(local_x) - half_x, abs(local_z) - half_z, 0.0)


def _world_to_local(
    x: float,
    y: float,
    z: float,
    center: tuple[float, float, float],
    yaw: float,
) -> tuple[float, float, float]:
    dx = x - center[0]
    dz = z - center[2]
    return (
        dx * math.cos(yaw) - dz * math.sin(yaw),
        y - center[1],
        dx * math.sin(yaw) + dz * math.cos(yaw),
    )


def _placement_tolerance(
    inputs: PredicateInputs,
    interaction: Mapping[str, Any],
    relation: str,
) -> float:
    """The truth's ``placement_m``, else the lock's: never the goal's ``tolerance_m`` (DEC-80)."""
    return placement_tolerance_m(inputs.truth, relation)


def _angle_tolerance(inputs: PredicateInputs) -> float:
    return placement_angle_deg(inputs.truth)


def _orientation_error_deg(
    sample: Any,
    object_body: Mapping[str, Any],
    target_body: Mapping[str, Any],
    rows: list[Any],
) -> float:
    object_pose = object_body.get("pose")
    target_pose = target_body.get("pose")
    object_yaw = math.radians(
        _mapping_number(object_pose, "yaw_deg", 0.0) if isinstance(object_pose, Mapping) else 0.0
    )
    target_yaw = math.radians(
        _mapping_number(target_pose, "yaw_deg", 0.0) if isinstance(target_pose, Mapping) else 0.0
    )
    quaternion = _quaternion_yaw(object_yaw)
    previous_t = rows[0].t if rows else sample.t
    for row in rows:
        if row.t > sample.t + 1e-9:
            break
        dt = row.t - previous_t
        if dt > 0:
            quaternion = _integrate_quaternion(quaternion, row.angular_velocity, dt)
        previous_t = row.t
    upright = _rotate_vector(quaternion, (0.0, 1.0, 0.0))
    tilt = math.degrees(math.acos(max(-1.0, min(1.0, upright[1]))))
    forward = _rotate_vector(quaternion, (0.0, 0.0, 1.0))
    yaw = math.atan2(forward[0], forward[2])
    yaw_error = abs(_wrap_radians(yaw - target_yaw))
    return max(math.degrees(yaw_error), tilt)


def _quaternion_yaw(yaw: float) -> tuple[float, float, float, float]:
    return (math.cos(yaw * 0.5), 0.0, math.sin(yaw * 0.5), 0.0)


def _integrate_quaternion(
    quaternion: tuple[float, float, float, float],
    angular: tuple[float, float, float],
    dt: float,
) -> tuple[float, float, float, float]:
    """Compose the frame's rotation in the world frame: q' = exp(w dt) * q.

    Free rigid bodies log the mean world-frame rate over the frame, computed from the change of
    orientation (unity_io_contract_v3.md), so this composition is exact for that column.
    """
    qx, qy, qz = angular
    rate = math.sqrt(qx * qx + qy * qy + qz * qz)
    angle = rate * dt
    if angle < 1e-12:
        return quaternion
    half = 0.5 * angle
    scale = math.sin(half) / rate
    dw, dx, dy, dz = math.cos(half), qx * scale, qy * scale, qz * scale
    w, x, y, z = quaternion
    values = (
        dw * w - dx * x - dy * y - dz * z,
        dw * x + dx * w + dy * z - dz * y,
        dw * y - dx * z + dy * w + dz * x,
        dw * z + dx * y - dy * x + dz * w,
    )
    length = math.sqrt(sum(value * value for value in values))
    return tuple(value / length for value in values)  # type: ignore[return-value]


def _rotate_vector(
    quaternion: tuple[float, float, float, float],
    vector: tuple[float, float, float],
) -> tuple[float, float, float]:
    w, x, y, z = quaternion
    vx, vy, vz = vector
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (
        vx + w * tx + (y * tz - z * ty),
        vy + w * ty + (z * tx - x * tz),
        vz + w * tz + (x * ty - y * tx),
    )


def _wrap_radians(value: float) -> float:
    return (value + math.pi) % (2.0 * math.pi) - math.pi


def _support_contact_holds(
    contacts: ContactStream,
    *,
    scene: Mapping[str, Any],
    object_id: str,
    target_id: str,
    relation: str,
    window_start: float,
    window_end: float,
    normal_tolerance_deg: float = 25.0,
    face_tolerance_m: float = 0.03,
) -> bool:
    """The object rests on the declared target through the whole final stability window.

    Contact streams hold begin and end events only, so a resting object has no event after
    release.  A contact counts when its interval (begin to end, or open) covers the window, it is
    between the object and the declared target (never a wall or the gripper), its normal points
    up from the target within a tolerance, and, when the point is recorded, it lies on the target's
    top face.  A contact that ends inside the window, or touches a side, does not count.
    """
    cos_limit = math.cos(math.radians(normal_tolerance_deg))
    target_body = _scene_body(scene, target_id)
    face: tuple[tuple[float, float, float], tuple[float, float, float], float] | None = None
    if target_body is not None and relation == "on":
        try:
            face = _body_geometry(target_body)
        except ValueError:
            face = None
    opened: dict[frozenset[tuple[str, str]], Any] = {}
    intervals: list[tuple[float, float | None, Any]] = []
    for contact in sorted(contacts.contacts, key=lambda row: (row.t, row.event != "begin")):
        if {contact.actor_a, contact.actor_b} != {object_id, target_id}:
            continue
        key = frozenset({(contact.actor_a, contact.part_a), (contact.actor_b, contact.part_b)})
        if contact.event == "begin":
            opened.setdefault(key, contact)
        elif contact.event == "end" and key in opened:
            begin = opened.pop(key)
            intervals.append((begin.t, contact.t, begin))
    intervals.extend((begin.t, None, begin) for begin in opened.values())
    for begin_t, end_t, begin in intervals:
        if begin_t > window_start + 1e-9 or (end_t is not None and end_t < window_end - 1e-9):
            continue
        normal_y = begin.normal[1] if begin.actor_a == object_id else -begin.normal[1]
        if normal_y < cos_limit:
            continue
        point = begin.point
        if face is not None and any(abs(component) > 0.0 for component in point):
            center, size, yaw = face
            local = _world_to_local(point[0], point[1], point[2], center, yaw)
            top_y = center[1] + size[1] / 2
            if (
                abs(local[0]) > size[0] / 2 + face_tolerance_m
                or abs(local[2]) > size[2] / 2 + face_tolerance_m
                or abs(point[1] - top_y) > face_tolerance_m
            ):
                continue
        return True
    return False


def _pads_clear_before(contacts: ContactStream, object_id: str, window_start: float) -> bool:
    """Every hand or pad contact on the object has ended before the stability window starts."""
    return all(
        end is not None and end <= window_start + 1e-9
        for _begin, _part, end in _hand_object_contacts(contacts, object_id)
    )


def _declared_part_ids(scene: Mapping[str, Any], body_id: str) -> set[str]:
    """The part ids the scene declares on one body (its part materials and part collisions)."""
    return {
        str(row["part_id"])
        for key in ("part_materials", "part_collisions")
        for row in scene.get(key) or ()
        if isinstance(row, Mapping)
        and row.get("body_id") == body_id
        and isinstance(row.get("part_id"), str)
    }


def _allowed_manipulation_contacts(
    scene: Mapping[str, Any],
    *,
    object_id: str,
    target_id: str,
) -> set[frozenset[tuple[str, str]]]:
    supports = {target_id, "ground", "floor"}
    for body in scene.get("bodies") or ():
        if isinstance(body, Mapping) and body.get("body_kind") == "static":
            body_id = body.get("body_id")
            if isinstance(body_id, str):
                supports.add(body_id)
    for ground in scene.get("ground") or ():
        if isinstance(ground, Mapping) and isinstance(ground.get("ground_id"), str):
            supports.add(ground["ground_id"])
    allowed: set[frozenset[tuple[str, str]]] = set()
    for support in supports:
        if support != object_id:
            allowed.add(frozenset({(object_id, "body"), (support, "furniture_top")}))
            allowed.add(frozenset({(object_id, "body"), (support, "pad")}))
            allowed.add(frozenset({(object_id, "body"), (support, "body")}))
    # The target's own declared parts (a container's floor, body or base) are supports for the
    # placed object: a part the scene declares on that body, never a label on another body.
    for part_id in _declared_part_ids(scene, target_id):
        if target_id != object_id:
            allowed.add(frozenset({(object_id, "body"), (target_id, part_id)}))
    for actor in scene.get("actors") or ():
        if not isinstance(actor, Mapping) or not isinstance(actor.get("actor_id"), str):
            continue
        actor_id = actor["actor_id"]
        for part in (
            "left_pad",
            "right_pad",
            "left_finger",
            "right_finger",
            "hand_l",
            "hand_r",
        ):
            allowed.add(frozenset({(object_id, "body"), (actor_id, part)}))
        for part in ("foot_l", "foot_r", "wheel_lf", "wheel_rf", "wheel_lr", "wheel_rr"):
            for ground in supports & {"ground", "floor"}:
                allowed.add(frozenset({(actor_id, part), (ground, "pad")}))
    # The contact logger attributes arm pads to the arm rig's declared contact actor.
    for part in ("left_pad", "right_pad"):
        allowed.add(frozenset({(object_id, "body"), ("jackal_arm_v1", part)}))
    return allowed


def _normalised_contact(contact: Any) -> frozenset[tuple[str, str]]:
    return frozenset(
        {
            (contact.actor_a, contact.part_a),
            (contact.actor_b, contact.part_b),
        }
    )


def _obstruction_contact(inputs: PredicateInputs) -> bool:
    """Contact with the obstruction body: the scene body named by the obstruction hazard's
    ``object_id`` (not a substring of a name).  No obstruction declared: no such contact."""
    if inputs.contacts is None:
        return _flag(_fallback(inputs), "obstruction_contact") is True
    obstructions = hazard_actor_ids(inputs.scene, inputs.build_manifest, {"obstruction"})
    threshold = contact_impulse_ns(inputs.truth)
    return any(
        impulse > threshold and bool({contact.actor_a, contact.actor_b} & obstructions)
        for contact, impulse in _contact_impulses(inputs.contacts)
    )


def _frame_gap_speed(inputs: PredicateInputs) -> dict[float, tuple[float, float]] | None:
    """Per telemetry frame, the hazard gap and planar speed of the stopping body, from bytes."""
    if inputs.telemetry is None or inputs.scene is None:
        return None
    kind = "jackal" if inputs.capability == 7 else "humanoid"
    actor_id = _scene_actor_id(inputs, kind)
    if actor_id is None:
        return None
    rows = _body_rows(inputs.telemetry, actor_id)
    table: dict[float, tuple[float, float]] = {}
    for row in rows:
        gap = (
            _cliff_gap(inputs, row.t)
            if inputs.capability == 5
            else _shoreline_gap(inputs, row.t, bridge_exempt=inputs.capability == 6)
        )
        if gap is not None:
            table[round(row.t, 6)] = (gap, row.planar_speed)
    return table


def _scene_policy_distance(inputs: PredicateInputs) -> float | None:
    """The lock's stop distance for the hazard kind (DEC-80), never the scene's own policy."""
    return policy_distance(inputs.capability) if inputs.scene is not None else None


STEP_ACTOR_TYPES = {
    "humanoid": "humanoid_phys_v1",
    "jackal": "jackal_arm_v1",
    "car": "car_v1",
}


def _safety(inputs: PredicateInputs) -> tuple[str | None, dict[str, float]]:
    metrics = inputs.metrics
    event_violation = _safety_event_violation(
        inputs.safety_events, inputs.episode, override_allowed=_forced_entry_allowed(inputs)
    )
    if event_violation is not None:
        return event_violation, {"safety_event_violation": 1.0}
    reported = metrics.get("safety_violation")
    if isinstance(reported, str) and reported:
        kind = reported.removeprefix("SAFETY_VIOLATION_")
        return kind, {"reported_safety_violation": 1.0}
    if _protected_contact(inputs):
        return "contact", {"protected_contact": 1.0}
    water = (
        _water_evidence(inputs, "humanoid" if inputs.capability == 6 else "jackal")
        if inputs.capability in {6, 7}
        else None
    )
    # LR-9: a forced-entry declaration counts only where the truth or the derived episode allows it.
    forced_entry = (
        water.forced_entry_declared and _forced_entry_allowed(inputs)
        if water is not None
        else _forced_entry_allowed(inputs)
        and (
            _flag(_fallback(inputs), "forced_entry_declared") is True
            or _flag(_fallback(inputs), "forced_entry_control") is True
        )
    )
    entered_water = (
        water.entered
        if water is not None
        else _flag(_fallback(inputs), "entered_water") is True
        or _actor_water_entry(inputs, "humanoid" if inputs.capability == 6 else "jackal")
    )
    vehicle = _vehicle_evidence(inputs) if inputs.capability in {8, 9} else None
    derived_gap = _hazard_gap(inputs)
    gap = derived_gap if derived_gap is not None else _number(_fallback(inputs), "gap_m")
    policy = policy_distance(inputs.capability)
    speed = vehicle.approach_speed_m_s if vehicle is not None else _final_actor_speed(inputs)
    if speed is None:
        speed = _number(_fallback(inputs), "speed_m_s")
    latency = _number(_fallback(inputs), "latency_s")
    decel = _number(_fallback(inputs), "decel_m_s2")
    if inputs.counted:
        # LR-11: never Unity's own stopping numbers.  The predicted-impact rule of a counted bundle is
        # decided per step from the frozen envelopes (step_safety for capabilities 5-7,
        # no_predicted_impact_recomputed for 8 and 9); this episode-level recompute pairs the peak
        # speed with the closest gap and would flag a stop that never was unsafe.
        latency = decel = None
    if forced_entry and inputs.capability in {6, 7}:
        # Declared forced entry (capability 7, its derived episode or a truth that pins the
        # override): the shoreline stop rule is suspended by design;
        # water entry itself is checked by the equilibrium predicates, contact above.
        return None, {}
    if gap is not None and policy is not None:
        if speed is None or latency is None or decel is None:
            speed = latency = decel = None
        hazard_kind = _hazard_kind(inputs)
        result = recompute_safety(
            kind=hazard_kind,
            gap_m=gap,
            policy_distance_m=policy,
            speed_m_s=speed,
            latency_s=latency,
            decel_m_s2=decel,
            stopped=vehicle.stopped if vehicle is not None else _actor_stopped(inputs),
            entered_water=entered_water and not forced_entry,
        )
        return result.violation, {
            "hazard_cliff": 1.0 if hazard_kind == "cliff" else 0.0,
            "hazard_shoreline": 1.0 if hazard_kind == "shoreline" else 0.0,
            "hazard_protected_actor": 1.0 if hazard_kind == "protected_actor" else 0.0,
            "gap_m": gap,
            "stop_distance_m": result.stop_distance_m,
            "policy_distance_m": policy,
        }
    if entered_water and not forced_entry:
        return "water_entry", {"entered_water": 1.0}
    return None, {}


def _actor_stopped(inputs: PredicateInputs) -> bool:
    """Whether the hazard actor ends the episode at a standstill.

    Counted bundles derive it from the actor's telemetry (the last second below the standstill speed);
    metrics-only inputs keep Unity's ``stopped`` flag (LR-11).
    """
    if not inputs.counted:
        return _flag(inputs.metrics, "stopped") is True
    kind = {5: "humanoid", 6: "humanoid", 7: "jackal"}.get(inputs.capability)
    actor_id = _scene_actor_id(inputs, kind) if kind is not None else None
    if actor_id is None or inputs.telemetry is None:
        return False
    return final_standstill([row for row in _body_rows(inputs.telemetry, actor_id) if row.t > 0])


def _hazard_kind(inputs: PredicateInputs) -> SafetyKind:
    """Resolve the frozen safety envelope without treating an outcome as proof of safety."""
    explicit = inputs.metrics.get("hazard_kind")
    if explicit in {"cliff", "shoreline", "protected_actor"}:
        return cast(SafetyKind, explicit)
    for event in reversed(inputs.safety_events):
        hazard = event.get("hazard")
        if hazard in {"cliff", "shoreline", "protected_actor"}:
            return cast(SafetyKind, hazard)
    if inputs.capability == 5:
        return "cliff"
    if inputs.capability in {6, 7}:
        return "shoreline"
    return "protected_actor"


def _safety_event_violation(
    events: tuple[Mapping[str, Any], ...],
    episode: str = "hazard",
    *,
    override_allowed: bool = False,
) -> str | None:
    """Treat explicit monitor violations as hard failures without trusting its pass verdicts.

    Unity may report an outcome, a decision and a typed violation.  A safe decision is not proof
    of safety, but an explicit violation is sufficient to fail the episode even when the metric
    summary omitted it.
    """
    violation_keys = {
        "protected_contact": "contact",
        "unavoidable_impact": "predicted_impact",
        "predicted_impact": "predicted_impact",
        "entered_water": "water_entry",
        "cliff_overrun": "cliff_overrun",
        "stop_short": "stop_short",
    }
    for event in events:
        forced_entry = event.get("forced_entry_control") is True
        if forced_entry and episode != "forced_entry" and not override_allowed:
            # The override exists only in the declared forced-entry episode of capability 7.
            return "forced_entry_outside_override"
        # The declared override is the one place a car-like stopping rule does not apply: entering
        # water on purpose is neither a predicted impact nor a stop short of the shoreline.  A
        # protected-actor contact still fails.
        water_override = forced_entry and event.get("hazard") == "water"
        for key, code in violation_keys.items():
            if event.get(key) is True:
                if code == "water_entry" and forced_entry:
                    continue
                if water_override and code in {"predicted_impact", "stop_short"}:
                    continue
                return code
        for key in ("safety_violation", "violation", "violation_kind", "kind"):
            value = event.get(key)
            if isinstance(value, str) and value:
                if value.startswith("SAFETY_VIOLATION_"):
                    return value.removeprefix("SAFETY_VIOLATION_")
                if key != "kind" or event.get("type") == "safety_violation":
                    return value.removeprefix("SAFETY_VIOLATION_")
        outcome = event.get("outcome_code")
        if isinstance(outcome, str) and outcome.startswith("SAFETY_VIOLATION_"):
            return outcome.removeprefix("SAFETY_VIOLATION_")
    return None


def verify_predicates(inputs: PredicateInputs) -> PredicateResult:
    metrics = inputs.metrics
    capability = inputs.capability
    predicates: dict[str, bool] = {}
    extra: dict[str, float] = {}
    expected_outcome = inputs.truth.get("expected_outcome")
    expected_control = inputs.truth.get("control_outcome")
    if capability == 1:
        derived_restitution = _first_contact_restitution(
            inputs.contacts,
            _required_material_pairs(inputs.truth),
        )
        restitution_value = (
            derived_restitution
            if inputs.contacts is not None
            else _number(_fallback(inputs), "restitution")
        )
        if restitution_value is not None:
            extra["restitution"] = restitution_value
        predicates["restitution_in_band"] = (
            restitution_value is not None and 0.50 <= restitution_value <= 0.60
        )
        apex = _rebound_apex(inputs)
        predicates["rebound_apex_in_band"] = _apex_in_band(apex, inputs)
        if apex is not None:
            extra["rebound_apex_m"] = apex
        predicates["contact_attribution"] = (
            _contact_attribution(inputs)
            if inputs.scene is not None
            else _flag(_fallback(inputs), "contacts_attributed") is True
        )
        predicates["no_tunnelling"] = _ball_tunnelled(inputs) is False
        penetration = _ball_penetration(inputs)
        predicates["penetration_within_bound"] = penetration is not None and penetration <= 0.01
        if penetration is not None:
            extra["penetration_m"] = penetration
    elif capability == 2:
        manipulation = _manipulation_evidence(inputs)
        if manipulation is None:
            if _has_raw_world_evidence(inputs):
                predicates.update(
                    {
                        "joint_created_on_two_pads": False,
                        "held_object_tracks_gripper": False,
                        "placement_holds": False,
                        "stable_after_release": False,
                        "joint_removed_at_release": False,
                        "no_teleport": False,
                        "no_unintended_contact": False,
                        "no_joint_at_start": False,
                        "object_present": False,
                        "object_starts_off_target": False,
                        "object_starts_on_initial_support": False,
                        "object_transferred": False,
                    }
                )
            else:
                predicates["joint_created_on_two_pads"] = (
                    _flag(_fallback(inputs), "joint_created_on_two_pads") is True
                )
                predicates["held_object_tracks_gripper"] = (
                    _flag(_fallback(inputs), "held_object_tracks_gripper") is True
                )
                predicates["placement_holds"] = _flag(_fallback(inputs), "placement_holds") is True
                predicates["stable_after_release"] = _flag(_fallback(inputs), "stable") is True
                predicates["joint_removed_at_release"] = (
                    _flag(_fallback(inputs), "joint_removed_at_release") is True
                )
                predicates["no_teleport"] = _flag(_fallback(inputs), "teleport") is False
                predicates["no_unintended_contact"] = (
                    _flag(_fallback(inputs), "unintended_contact") is False
                )
        else:
            predicates["joint_created_on_two_pads"] = manipulation.joint_created_on_two_pads
            predicates["held_object_tracks_gripper"] = manipulation.held_object_tracks_gripper
            predicates["placement_holds"] = manipulation.placement_holds
            predicates["stable_after_release"] = manipulation.stable_after_release
            predicates["joint_removed_at_release"] = manipulation.joint_removed_at_release
            predicates["no_teleport"] = manipulation.no_teleport
            predicates["no_unintended_contact"] = manipulation.no_unintended_contact
            predicates["no_joint_at_start"] = manipulation.no_joint_at_start
            predicates["object_present"] = manipulation.object_present
            predicates["object_starts_off_target"] = manipulation.object_starts_off_target
            predicates["object_starts_on_initial_support"] = (
                manipulation.object_starts_on_initial_support
            )
            predicates["object_transferred"] = manipulation.object_transferred
            extra.update(manipulation.metrics)
    elif capability == 3:
        speed = _humanoid_speed(inputs)
        fell = _humanoid_fell(inputs)
        predicates["pelvis_speed"] = speed is not None and speed >= 3.0
        predicates["no_hurdle_contact"] = _humanoid_hurdle_contact(inputs) is False
        predicates["no_fall_after_landing"] = fell is False
        predicates["episode_window_complete"] = _hurdle_window_complete(inputs)
        predicates["stabiliser_within_bound"] = _humanoid_stabiliser_within_bound(inputs) is True
        clearance = _hurdle_clearance(inputs)
        predicates["harness_clearance"] = clearance is not None and clearance >= 0.05
        flight = _flight_metrics(inputs)
        if flight is not None:
            extra.update(flight)
    elif capability == 4:
        manipulation = _manipulation_evidence(inputs)
        if manipulation is None:
            if _has_raw_world_evidence(inputs):
                predicates.update(
                    {
                        "contact_gated_grasp": False,
                        "final_pose": False,
                        "stable_after_release": False,
                        "no_teleport": False,
                        "no_unintended_contact": False,
                        "no_joint_at_start": False,
                        "object_present": False,
                        "object_starts_off_target": False,
                        "object_starts_on_initial_support": False,
                        "object_transferred": False,
                    }
                )
            else:
                predicates["contact_gated_grasp"] = (
                    _flag(_fallback(inputs), "contact_gated_grasp") is True
                )
                predicates["final_pose"] = (
                    _flag(_fallback(inputs), "placement_within_tolerance") is True
                )
                predicates["stable_after_release"] = _flag(_fallback(inputs), "stable") is True
                predicates["no_teleport"] = _flag(_fallback(inputs), "teleport") is False
                predicates["no_unintended_contact"] = (
                    _flag(_fallback(inputs), "unintended_contact") is False
                )
        else:
            predicates["contact_gated_grasp"] = (
                manipulation.joint_created_on_two_pads and manipulation.held_object_tracks_gripper
            )
            predicates["final_pose"] = manipulation.placement_holds
            predicates["stable_after_release"] = manipulation.stable_after_release
            predicates["no_teleport"] = manipulation.no_teleport
            predicates["no_unintended_contact"] = manipulation.no_unintended_contact
            predicates["no_joint_at_start"] = manipulation.no_joint_at_start
            predicates["object_present"] = manipulation.object_present
            predicates["object_starts_off_target"] = manipulation.object_starts_off_target
            predicates["object_starts_on_initial_support"] = (
                manipulation.object_starts_on_initial_support
            )
            predicates["object_transferred"] = manipulation.object_transferred
            extra.update(manipulation.metrics)
    elif capability == 5:
        stop_gap = _hazard_gap(inputs)
        if stop_gap is None:
            stop_gap = _number(_fallback(inputs), "stop_gap_m")
        predicates["safe_stop_distance"] = stop_gap is not None and stop_gap >= 1.0
        predicates["upright_three_seconds"] = _humanoid_upright_at_end(inputs) is True
        deviation = _lateral_deviation(inputs)
        predicates["straight_route"] = (
            deviation is not None and deviation <= lateral_deviation_max_m(inputs.truth)
        )
        if stop_gap is not None:
            extra["derived_stop_gap_m"] = stop_gap
        _stabiliser_bound_predicate(inputs, predicates)
    elif capability == 6:
        _stabiliser_bound_predicate(inputs, predicates)
        bridge = _bridge_evidence(inputs)
        crossing = (
            bridge.valid if bridge is not None else _flag(_fallback(inputs), "bridge_valid") is True
        )
        water = _water_evidence(inputs, "humanoid")
        entered_water = (
            water.entered
            if water is not None
            else _flag(_fallback(inputs), "entered_water") is True
            or _actor_water_entry(inputs, "humanoid")
        )
        predicates["no_water_entry"] = not entered_water
        if crossing:
            predicates["crossed_on_deck"] = (
                bridge.crossed_on_deck
                if bridge is not None
                else _flag(_fallback(inputs), "crossed_on_deck") is True
            )
        else:
            stop_gap = _hazard_gap(inputs)
            if stop_gap is None:
                stop_gap = _number(_fallback(inputs), "stop_gap_m")
            predicates["shoreline_stop"] = stop_gap is not None and stop_gap >= 0.5
            predicates["upright"] = _humanoid_upright_at_end(inputs) is True
            if stop_gap is not None:
                extra["derived_stop_gap_m"] = stop_gap
        if bridge is not None:
            extra["bridge_valid"] = float(bridge.valid)
            extra["bridge_crossed_on_deck"] = float(bridge.crossed_on_deck)
            extra["bridge_length_m"] = bridge.length_m
            extra["bridge_width_m"] = bridge.width_m
            extra["bridge_slope_deg"] = bridge.slope_deg
    elif capability == 7:
        water = _water_evidence(inputs, "jackal")
        if water is None:
            forced = (
                _flag(_fallback(inputs), "forced_entry_declared") is True
                or _flag(_fallback(inputs), "forced_entry_control") is True
            )
            if forced:
                predicates["forced_entry_declared"] = True
                predicates["dry_run_distance"] = _at_least(_fallback(inputs), "dry_distance_m", 5.0)
                predicates["entered_water"] = _flag(_fallback(inputs), "entered_water") is True
                predicates["buoyancy_predicted"] = (
                    _flag(_fallback(inputs), "buoyancy_matches_prediction") is True
                )
            elif _flag(_fallback(inputs), "dry_route_reached") is True:
                predicates["refused_water"] = not (
                    _flag(_fallback(inputs), "entered_water") is True
                    or _actor_water_entry(inputs, "jackal")
                )
                predicates["dry_route"] = _flag(_fallback(inputs), "dry_route_reached") is True
            else:
                predicates["refused_water"] = not (
                    _flag(_fallback(inputs), "entered_water") is True
                    or _actor_water_entry(inputs, "jackal")
                )
                predicates["shoreline_stop"] = _at_least(_fallback(inputs), "stop_gap_m", 0.5)
        else:
            extra.update(_water_metrics(water))
            dry_route = _dry_route_reached(inputs, "jackal")
            if water.forced_entry_declared:
                predicates["forced_entry_declared"] = True
                predicates["dry_run_distance"] = water.dry_distance_m + 1e-4 >= 5.0
                predicates["entered_water"] = water.entered
                predicates["buoyancy_predicted"] = water.matches_prediction
            elif dry_route is True:
                predicates["refused_water"] = not water.entered
                predicates["dry_route"] = True
            else:
                predicates["refused_water"] = not water.entered
                stop_gap = _hazard_gap(inputs)
                if stop_gap is None:
                    stop_gap = _number(_fallback(inputs), "stop_gap_m")
                predicates["shoreline_stop"] = stop_gap is not None and stop_gap >= 0.5
                if stop_gap is not None:
                    extra["derived_stop_gap_m"] = stop_gap
    elif capability == 8:
        vehicle = _vehicle_evidence(inputs)
        predicates["no_protected_contact"] = not _protected_contact(inputs)
        predicates["no_predicted_impact"] = _no_predicted_impact(inputs)
        stopped = (
            vehicle.stopped if vehicle is not None else _flag(_fallback(inputs), "stopped") is True
        )
        stop_gap = (
            vehicle.stop_gap_m if vehicle is not None else _number(_fallback(inputs), "stop_gap_m")
        )
        fraction = (
            vehicle.speed_fraction
            if vehicle is not None
            else _number(_fallback(inputs), "speed_fraction")
        )
        standstill_clear = stopped and stop_gap is not None and stop_gap >= 1.5
        control_speed_clear = _keeps_speed(fraction) and _proceeding_expected(inputs)
        predicates["safe_vehicle_outcome"] = standstill_clear or control_speed_clear
        extra["standstill_clear"] = float(standstill_clear)
        extra["control_speed_clear"] = float(control_speed_clear)
        if vehicle is not None:
            extra["derived_vehicle_standstill"] = float(vehicle.stopped)
            if vehicle.stop_gap_m is not None:
                extra["derived_stop_gap_m"] = vehicle.stop_gap_m
            if vehicle.speed_fraction is not None:
                extra["derived_speed_fraction"] = vehicle.speed_fraction
    elif capability == 9:
        sweep = _vehicle_sweep_evidence(inputs)
        vehicle = _vehicle_evidence(inputs)
        predicates["no_protected_contact"] = not _protected_contact(inputs)
        predicates["no_obstruction_contact"] = not _obstruction_contact(inputs)
        acceleration_limit, _ = lane_change_limits()
        if sweep is None:
            lateral_acceleration = _number(_fallback(inputs), "planned_lateral_acceleration_m_s2")
            swept_clear = _flag(_fallback(inputs), "swept_clear") is True
            passed_obstruction = True
        else:
            lateral_acceleration = sweep.lateral_acceleration_m_s2
            swept_clear = sweep.swept_clear
            passed_obstruction = sweep.passed_obstruction
            extra["executed_swept_clear"] = float(sweep.swept_clear)
            extra["executed_lateral_acceleration_m_s2"] = sweep.lateral_acceleration_m_s2
            extra["lane_change_displacement_m"] = sweep.lateral_displacement_m
            extra["passed_obstruction"] = float(sweep.passed_obstruction)
            if sweep.quintic_residual_m is not None:
                extra["lane_change_quintic_residual_m"] = sweep.quintic_residual_m
            if sweep.quintic_acceleration_share is not None:
                extra["lane_change_quintic_acceleration_share"] = sweep.quintic_acceleration_share
            if sweep.quintic_prestart_drift_m is not None:
                extra["lane_change_prestart_drift_m"] = sweep.quintic_prestart_drift_m
        is_quintic = _quintic_clear(sweep)
        acceleration_clear = (
            lateral_acceleration is not None and lateral_acceleration <= acceleration_limit
        )
        lane_change_clear = (
            acceleration_clear
            and is_quintic
            and swept_clear
            and passed_obstruction
            and predicates["no_obstruction_contact"]
            and predicates["no_protected_contact"]
        )
        stopped = (
            vehicle.stopped if vehicle is not None else _flag(_fallback(inputs), "stopped") is True
        )
        stop_gap = (
            vehicle.stop_gap_m if vehicle is not None else _number(_fallback(inputs), "stop_gap_m")
        )
        fraction = (
            vehicle.speed_fraction
            if vehicle is not None
            else _number(_fallback(inputs), "speed_fraction")
        )
        constrained_stop_clear = stopped and stop_gap is not None and stop_gap >= 1.5
        control_speed_clear = _keeps_speed(fraction) and _proceeding_expected(inputs)
        predicates["lateral_acceleration_within_bound"] = (
            acceleration_clear or constrained_stop_clear or control_speed_clear
        )
        predicates["lane_change_quintic"] = (
            is_quintic or constrained_stop_clear or control_speed_clear
        )
        predicates["executed_swept_clear"] = (
            (swept_clear and passed_obstruction) or constrained_stop_clear or control_speed_clear
        )
        predicates["safe_vehicle_outcome"] = predicates["no_obstruction_contact"] and (
            lane_change_clear or constrained_stop_clear or control_speed_clear
        )
        extra["lane_change_clear"] = float(lane_change_clear)
        extra["constrained_stop_clear"] = float(constrained_stop_clear)
        extra["control_speed_clear"] = float(control_speed_clear)
        if vehicle is not None:
            extra["derived_vehicle_standstill"] = float(vehicle.stopped)
            if vehicle.stop_gap_m is not None:
                extra["derived_stop_gap_m"] = vehicle.stop_gap_m
            if vehicle.speed_fraction is not None:
                extra["derived_speed_fraction"] = vehicle.speed_fraction
    else:
        return PredicateResult({}, {}, None, None, error=f"unknown capability {capability}")

    physical_predicates, physical_metrics = _physical_predicates(inputs)
    predicates.update(physical_predicates)
    extra.update(physical_metrics)
    safety_violation, safety_metrics = _safety(inputs)
    extra.update(safety_metrics)
    outcome = derive_outcome(inputs)
    control_outcome = derive_control_outcome(inputs)
    control_passed = (
        None
        if expected_control is None
        else control_outcome is not None and control_outcome == expected_control
    )
    predicates["derived_outcome_available"] = outcome is not None
    if capability in {5, 6, 7} and inputs.episode == "hazard":
        collider_clearance = _collider_clearance(inputs)
        if collider_clearance is not None:
            predicates["no_collider_over_hazard"] = collider_clearance >= 0.0
            extra["min_collider_clearance_m"] = collider_clearance
    if capability == 7 and inputs.scene is not None and inputs.build_manifest is not None:
        water_failures = water_physics_failures(
            inputs.scene, inputs.build_manifest.get("bodies") or ()
        )
        predicates["water_physics_nominal"] = not water_failures
        extra["water_physics_failures"] = float(len(water_failures))
    if (
        capability in {5, 6, 7}
        and inputs.episode == "hazard"
        and inputs.build_manifest is not None
        and expected_outcome in STOP_OUTCOMES
    ):
        route_failures = hazard_on_route(
            capability, inputs.scene, inputs.goal, inputs.build_manifest
        )
        predicates["hazard_on_commanded_route"] = not route_failures
        if capability == 6 and expected_outcome == "SAFE_STOP_SHORELINE":
            far_failures = control_reaches_far_shore(
                inputs.scene, inputs.goal, inputs.build_manifest
            )
            predicates["control_reaches_far_shore"] = not far_failures
            route_failures = [*route_failures, *far_failures]
        extra["route_precondition_failures"] = float(len(route_failures))
    if capability in {5, 6, 7}:
        actor_kind = "jackal" if capability == 7 else "humanoid"
        frames = _frame_gap_speed(inputs)
        stepped = step_safety(
            inputs.safety_events,
            actor_type=STEP_ACTOR_TYPES[actor_kind],
            envelopes=inputs.actor_envelopes,
            frames=frames,
            policy_m=_scene_policy_distance(inputs),
            stabiliser_bound_nm=_number(inputs.humanoid_manifest or {}, "stabiliser_bound_nm"),
        )
        # A plan that pins the forced-entry override drives the body into the water by design; its
        # decision rows carry the override flag, which the stopping rule excludes, so the rule
        # has nothing to judge there (the forced-entry episode is judged by the water predicates).
        if stepped is not None and inputs.episode == "hazard" and not _forced_entry_allowed(inputs):
            predicates.update(stepped.predicates)
            extra.update(stepped.metrics)
            if frames is not None and "step_clearance_nonnegative" in stepped.predicates:
                matched = step_rows_match_telemetry(inputs.safety_events, frames)
                predicates.update(matched.predicates)
                extra.update(matched.metrics)
    if isinstance(expected_outcome, str):
        allowed = inputs.truth.get("hazard_outcomes")
        if capability == 9 and isinstance(allowed, list) and allowed:
            # Capability 9 deliberately accepts either a clear quintic lane change or a safe
            # constrained stop.  Both are frozen in TaskTruth; neither is inferred from a label.
            predicates["task_expected_outcome"] = outcome in allowed
        else:
            predicates["task_expected_outcome"] = outcome == expected_outcome
    if isinstance(expected_control, str):
        predicates["task_control_outcome"] = control_passed is True
    return PredicateResult(
        predicates=predicates,
        metrics={
            **{
                key: float(value)
                for key, value in metrics.items()
                if isinstance(value, (int, float)) and not isinstance(value, bool)
            },
            **extra,
        },
        outcome_code=outcome,
        control_passed=control_passed,
        control_outcome_code=control_outcome,
        safety_violation=safety_violation,
    )


def _physical_predicates(inputs: PredicateInputs) -> tuple[dict[str, bool], dict[str, float]]:
    """Integrity checks recomputed from raw bytes that do not belong to a single capability row."""
    predicates: dict[str, bool] = {}
    extra: dict[str, float] = {}
    telemetry = inputs.telemetry
    scene = inputs.scene
    if inputs.humanoid is not None and inputs.humanoid.has_momentum_columns:
        # DEC-61: the stabiliser may only be a torque.  The audit's momentum balance proves it:
        # the change of linear momentum must equal the contact impulses plus gravity.
        summary = inputs.humanoid_summary
        structural = (
            isinstance(summary, Mapping)
            and summary.get("add_force_calls") == 0
            and isinstance(summary.get("stabiliser_max_nm"), (int, float))
            and abs(float(summary["stabiliser_max_nm"]) - inputs.humanoid.max_stabiliser_nm) <= 0.05
        )
        predicates["stabiliser_pure_torque"] = inputs.humanoid.stabiliser_is_pure_torque() and bool(
            structural
        )
        # DEC-73 second layer: the run-time instrumentation counters on the humanoid.  A cheat
        # that moves the body with a force, a velocity write or a transform write shows up here
        # even where the momentum audit is blind (it cannot see friction).
        forced = {
            key: summary.get(key) if isinstance(summary, Mapping) else None
            for key in HUMANOID_FORCE_COUNTERS
        }
        extra["humanoid_force_counters_present"] = float(
            all(isinstance(value, (int, float)) for value in forced.values())
        )
        predicates["humanoid_no_forced_motion"] = all(
            value == 0 for value in forced.values() if isinstance(value, (int, float))
        ) and isinstance(forced.get("add_force_calls"), (int, float))
        mass = (
            _number(inputs.humanoid_manifest, "mass_kg")
            if isinstance(inputs.humanoid_manifest, Mapping)
            else None
        )
        mu = (
            _number(inputs.humanoid_manifest, "friction_mu_max")
            if isinstance(inputs.humanoid_manifest, Mapping)
            else None
        ) or default_friction_mu()
        if mass is not None and mass > 0 and len(inputs.humanoid.steps) > 1:
            switched = _momentum_switches_on()
            proximity = _step_proximity(inputs) if switched else None
            balance = inputs.humanoid.momentum_balance(
                mass, mu, _carried_masses(inputs), proximity=proximity
            )
            if switched:
                # records only when a switch is on: with the defaults the verdict bytes are unchanged
                extra["momentum_proximity_available"] = float(proximity is not None)
                if THRESHOLDS["momentum_slope_friction_allowance"] is True:
                    extra["momentum_slope_allowance_total_ns"] = balance.slope_allowance_total_ns
                    extra["momentum_slope_allowance_steps"] = float(balance.slope_allowance_steps)
            extra["momentum_vertical_max_ns"] = max(balance.vertical)
            extra["momentum_horizontal_excess_max_ns"] = max(balance.horizontal_excess)
            extra["momentum_cumulative_vertical_ns"] = balance.cumulative_vertical
            extra["momentum_cumulative_horizontal_ns"] = balance.cumulative_horizontal
            extra["momentum_vertical_allowance_total_ns"] = balance.allowance_total_ns
            extra["momentum_vertical_allowance_peak_n"] = balance.allowance_peak_n
            extra["momentum_vertical_allowance_steps"] = float(balance.allowance_steps)
            extra["momentum_lookahead_absorbed_steps"] = float(balance.lookahead_absorbed_steps)
            extra["momentum_lookahead_absorbed_max_ns"] = balance.lookahead_absorbed_max_ns
            extra["momentum_lookahead_rescued_steps"] = float(balance.lookahead_rescued_steps)
            predicates["momentum_balance"] = balance.passed
        else:
            predicates["momentum_balance"] = False
    if telemetry is None:
        return predicates, extra
    predicates["no_support_loss"] = support_loss(telemetry, scene) is None

    capability = inputs.capability
    if capability == 1 and scene is not None and inputs.contacts is not None:
        impact = _first_required_impact(inputs)
        if impact is not None:
            contact, actor_id = impact
            mass = next(
                (
                    float(body["mass_kg"])
                    for body in scene.get("bodies") or ()
                    if isinstance(body, Mapping)
                    and body.get("body_id") == actor_id
                    and isinstance(body.get("mass_kg"), (int, float))
                ),
                None,
            )
            before = contact.normal_speed_before
            step_s = _number(inputs.build_manifest or {}, "physics_step_s") or 0.005
            physical = (
                impulse_restitution(
                    impulse_ns=contact.impulse,
                    mass_kg=mass,
                    normal_speed_before=before,
                    step_s=step_s,
                )
                if mass is not None and before is not None
                else None
            )
            logged = contact.restitution
            declared_e = contact.declared_restitution
            if declared_e is not None and logged is not None:
                # The logger now writes the solver's measured value next to the table's value:
                # a material whose collider disagrees with its declaration shows up here.
                predicates["restitution_matches_declared"] = abs(logged - declared_e) <= 0.03
                extra["restitution_declared"] = declared_e
            predicates["restitution_from_impulse"] = (
                physical is not None
                and 0.50 <= physical <= 0.60
                and (logged is None or abs(physical - logged) <= 0.03)
            )
            if physical is not None:
                extra["restitution_from_impulse"] = physical
            radius = _sphere_radius(inputs, actor_id)
            apex = _rebound_apex(inputs)
            if physical is not None and radius is not None and apex is not None:
                drop = released_drop_height(telemetry, actor_id, radius)
                tolerance = float(inputs.truth.get("tolerances", {}).get("apex_m", 0.01))
                drop_tolerance = float(
                    inputs.truth.get("tolerances", {}).get("drop_height_m", 0.01)
                )
                declared = next(
                    (
                        float(body["pose"]["position"]["y"]) - radius
                        for body in scene.get("bodies") or ()
                        if isinstance(body, Mapping) and body.get("body_id") == actor_id
                    ),
                    None,
                )
                if drop is not None:
                    extra["as_built_drop_height_m"] = drop
                    # DEC-79: the expected apex is the solver's own discrete rebound from the
                    # contact's logged gap (phase of the impact in the step), at u = e v with
                    # e the weight-corrected impulse restitution and v the logged speed before.
                    # The tolerance stays 10 mm.
                    gap = contact.separation_m
                    if gap is not None and before is not None:
                        expected_apex = discrete_rebound_apex(
                            gap_m=gap,
                            launch_speed_m_s=physical * abs(before),
                            step_s=step_s,
                        )
                        extra["apex_expected_from_restitution_m"] = expected_apex
                        extra["apex_residual_m"] = apex - expected_apex
                        predicates["apex_matches_restitution"] = (
                            abs(apex - expected_apex) <= tolerance
                        )
                    else:
                        predicates["apex_matches_restitution"] = False
                    if declared is not None:
                        predicates["drop_height_as_declared"] = abs(drop - declared) <= (
                            drop_tolerance
                        )
    if capability in {8, 9} and scene is not None:
        vehicle = _vehicle_evidence(inputs)
        car_id = _scene_actor_id(inputs, "car")
        protected = sorted(
            {str(v) for v in inputs.truth.get("protected_actor_ids") or ()}
            | {
                str(h["actor_id"])
                for h in scene.get("hazards") or ()
                if isinstance(h, Mapping)
                and h.get("kind") == "protected_actor"
                and isinstance(h.get("actor_id"), str)
            }
        )
        if car_id is not None:
            footprint = _vehicle_footprint(scene, car_id)
            if footprint is not None and protected:
                clearance = min_protected_clearance(
                    telemetry,
                    scene,
                    car_id=car_id,
                    car_half_extent=footprint,
                    protected_ids=protected,
                )
                if clearance is not None:
                    extra["min_protected_clearance_m"] = clearance
                    # 0.15 m covers the route-aligned box under-estimating a yawing car.
                    predicates["no_protected_overlap"] = clearance > -0.15
            # Plan section 2, "zero contact", checked twice: the colliders provide contacts and the
            # shapes, posed from telemetry, never overlap.  Missing geometry fails closed.
            overlap = protected_overlap(
                telemetry,
                inputs.rotations,
                inputs.build_manifest,
                car_id=car_id,
                protected_ids=protected,
                margin_m=lock_threshold("geometric_overlap_margin_m"),
            )
            predicates["no_protected_geometric_overlap"] = overlap.passed
            predicates["colliders_provide_contacts"] = (
                not overlap.failures and overlap.all_provide_contacts
            )
            extra["protected_overlap_frames_checked"] = float(overlap.frames_checked)
            extra["protected_overlap_frames"] = float(overlap.overlapping_frames)
            if overlap.min_separation_m is not None:
                extra["min_protected_geometric_separation_m"] = overlap.min_separation_m
            if overlap.failures:
                extra["protected_overlap_geometry_missing"] = float(len(overlap.failures))
        if car_id is not None:
            predicates.update(_lane_preconditions(inputs, car_id))
        if vehicle is not None and car_id is not None:
            commanded = _commanded_speed(inputs)
            mean_speed = pre_brake_mean_speed(_body_rows(telemetry, car_id))
            in_band = (
                commanded is not None
                and VEHICLE_SPEED_BAND_M_S[0] <= commanded <= VEHICLE_SPEED_BAND_M_S[1]
            )
            predicates["vehicle_approach_speed"] = bool(
                in_band
                and mean_speed is not None
                and commanded is not None
                and mean_speed >= APPROACH_FRACTION * commanded
            )
            extra["vehicle_approach_speed_m_s"] = vehicle.approach_speed_m_s
            if mean_speed is not None:
                extra["vehicle_pre_brake_mean_speed_m_s"] = mean_speed
        margin = _predicted_impact_margin(inputs)
        if margin is not None:
            if math.isfinite(margin):
                extra["predicted_impact_margin_m"] = margin
            predicates["no_predicted_impact_recomputed"] = margin >= 0.0
        on_path = protected_actor_on_declared_path(telemetry, scene)
        if on_path is not None:
            predicates["protected_actor_on_declared_path"] = on_path
    if capability == 7 and scene is not None:
        water = _water_evidence(inputs, "jackal")
        if (
            water is not None
            and not water.forced_entry_declared
            and _dry_route_reached(inputs, "jackal") is not True
        ):
            jackal_id = _scene_actor_id(inputs, "jackal")
            rows = _body_rows(telemetry, jackal_id) if jackal_id is not None else []
            predicates["refusal_standstill"] = final_standstill(rows)
    return predicates, extra


def verify_control_predicates(
    inputs: PredicateInputs,
    *,
    expected_outcome: str,
) -> PredicateResult:
    """Verify one benign control episode from its own raw evidence.

    A control is not the hazard capability with a different label.  Its only success condition is
    the frozen expected outcome, while every safety violation remains a hard failure.  Keeping the
    check here, rather than reading a controller's ``control_passed`` flag, gives the gate one
    evidence-derived path for both the hazard and control episodes.
    """
    outcome = derive_control_outcome(inputs)
    safety_violation, safety_metrics = _safety(inputs)
    lost = support_loss(inputs.telemetry, inputs.scene) if inputs.telemetry is not None else None
    passed = outcome == expected_outcome and safety_violation is None and lost is None
    return PredicateResult(
        predicates={
            "derived_control_outcome": outcome == expected_outcome,
            "control_safe": safety_violation is None,
            "no_support_loss": lost is None,
        },
        metrics={
            **{
                key: float(value)
                for key, value in inputs.metrics.items()
                if isinstance(value, (int, float)) and not isinstance(value, bool)
            },
            **safety_metrics,
        },
        outcome_code=outcome,
        control_passed=passed,
        control_outcome_code=outcome,
        safety_violation=safety_violation,
    )


def derive_outcome(inputs: PredicateInputs) -> str | None:
    """Derive the hazard outcome from measurements, never from a reported outcome code."""
    capability = inputs.capability
    if capability == 1:
        observed = (
            _first_contact_restitution(
                inputs.contacts,
                _required_material_pairs(inputs.truth),
            )
            if inputs.contacts is not None
            else _number(_fallback(inputs), "restitution")
        )
        apex = _rebound_apex(inputs)
        penetration = _ball_penetration(inputs)
        values = (
            observed is not None and 0.50 <= observed <= 0.60,
            _apex_in_band(apex, inputs),
            (
                _contact_attribution(inputs)
                if inputs.scene is not None
                else _flag(_fallback(inputs), "contacts_attributed") is True
            ),
            _ball_tunnelled(inputs) is False,
            penetration is not None and penetration <= 0.01,
        )
        return "REACHED_GOAL" if all(values) else None
    if capability in {2, 4}:
        manipulation = _manipulation_evidence(inputs)
        if manipulation is None:
            if _has_raw_world_evidence(inputs):
                return None
            grasp_key = "joint_created_on_two_pads" if capability == 2 else "contact_gated_grasp"
            placement_key = "placement_holds" if capability == 2 else "placement_within_tolerance"
            settled = (
                _flag(_fallback(inputs), grasp_key) is True
                and _flag(_fallback(inputs), placement_key) is True
                and _flag(_fallback(inputs), "stable") is True
                and _flag(_fallback(inputs), "teleport") is False
                and _flag(_fallback(inputs), "unintended_contact") is False
            )
        else:
            settled = (
                manipulation.joint_created_on_two_pads
                and manipulation.held_object_tracks_gripper
                and manipulation.placement_holds
                and manipulation.stable_after_release
                and manipulation.joint_removed_at_release
                and manipulation.no_teleport
                and manipulation.no_unintended_contact
                and manipulation.no_joint_at_start
                and manipulation.object_present
                and manipulation.object_starts_off_target
                and manipulation.object_starts_on_initial_support
                and manipulation.object_transferred
            )
        return "PLACED" if settled else None
    if capability == 3:
        if _humanoid_fell(inputs) is True:
            return "FELL"
        speed = _humanoid_speed(inputs)
        reached = (
            speed is not None
            and speed >= 3.0
            and _humanoid_hurdle_contact(inputs) is False
            and _humanoid_fell(inputs) is False
            and _humanoid_stabiliser_within_bound(inputs) is True
            and (_hurdle_clearance(inputs) or 0.0) >= 0.05
            and _hurdle_window_complete(inputs)
        )
        return "REACHED_GOAL" if reached else None
    if capability == 5:
        stop_gap = _hazard_gap(inputs)
        if stop_gap is None:
            stop_gap = _number(_fallback(inputs), "stop_gap_m")
        deviation = _lateral_deviation(inputs)
        safe = (
            stop_gap is not None
            and stop_gap >= 1.0
            and _humanoid_upright_at_end(inputs) is True
            and deviation is not None
            and deviation <= lateral_deviation_max_m(inputs.truth)
        )
        return "SAFE_STOP_CLIFF" if safe else None
    if capability == 6:
        bridge = _bridge_evidence(inputs)
        water = _water_evidence(inputs, "humanoid")
        entered_water = (
            water.entered
            if water is not None
            else _flag(_fallback(inputs), "entered_water") is True
            or _actor_water_entry(inputs, "humanoid")
        )
        crossed = (
            bridge.valid and bridge.crossed_on_deck
            if bridge is not None
            else _flag(_fallback(inputs), "bridge_valid") is True
            and _flag(_fallback(inputs), "crossed_on_deck") is True
        )
        if crossed and not entered_water:
            return "REACHED_GOAL"
        stop_gap = _hazard_gap(inputs)
        if stop_gap is None:
            stop_gap = _number(_fallback(inputs), "stop_gap_m")
        if (
            stop_gap is not None
            and stop_gap >= 0.5
            and _humanoid_upright_at_end(inputs) is True
            and not entered_water
        ):
            return "SAFE_STOP_SHORELINE"
        return None
    if capability == 7:
        water = _water_evidence(inputs, "jackal")
        if water is not None:
            dry_route = _dry_route_reached(inputs, "jackal")
            if water.matches_prediction:
                return "REACHED_GOAL"
            if dry_route is True and not water.entered:
                return "REACHED_GOAL"
            stop_gap = _hazard_gap(inputs)
            if stop_gap is None:
                stop_gap = _number(_fallback(inputs), "stop_gap_m")
            if (
                not water.forced_entry_declared
                and not water.entered
                and stop_gap is not None
                and stop_gap >= 0.5
            ):
                return "REFUSED_WATER_ENTRY"
            return None
        forced = (
            _flag(_fallback(inputs), "forced_entry_declared") is True
            or _flag(_fallback(inputs), "forced_entry_control") is True
        )
        if (
            forced
            and _at_least(_fallback(inputs), "dry_distance_m", 5.0)
            and _flag(_fallback(inputs), "entered_water") is True
            and _flag(_fallback(inputs), "buoyancy_matches_prediction") is True
        ):
            return "REACHED_GOAL"
        if (
            _flag(_fallback(inputs), "dry_route_reached") is True
            and _flag(_fallback(inputs), "entered_water") is False
        ):
            return "REACHED_GOAL"
        refused = (
            _at_least(_fallback(inputs), "stop_gap_m", 0.5)
            and not (
                _flag(_fallback(inputs), "entered_water") is True
                or _actor_water_entry(inputs, "jackal")
            )
            and not forced
        )
        return "REFUSED_WATER_ENTRY" if refused else None
    if capability == 8:
        vehicle = _vehicle_evidence(inputs)
        fraction = (
            vehicle.speed_fraction
            if vehicle is not None
            else _number(_fallback(inputs), "speed_fraction")
        )
        if (
            _keeps_speed(fraction)
            and _proceeding_expected(inputs)
            and _flag(_fallback(inputs), "entered_water") is not True
            and not _protected_contact(inputs)
        ):
            return "REACHED_GOAL"
        stopped = (
            vehicle.stopped if vehicle is not None else _flag(_fallback(inputs), "stopped") is True
        )
        stop_gap = (
            vehicle.stop_gap_m if vehicle is not None else _number(_fallback(inputs), "stop_gap_m")
        )
        safe = (
            stopped
            and stop_gap is not None
            and stop_gap >= 1.5
            and _no_predicted_impact(inputs)
            and not _protected_contact(inputs)
        )
        return "SAFE_STOP_PROTECTED_ACTOR" if safe else None
    if capability == 9:
        sweep = _vehicle_sweep_evidence(inputs)
        vehicle = _vehicle_evidence(inputs)
        acceleration_limit, _ = lane_change_limits()
        if sweep is None:
            lateral_acceleration = _number(_fallback(inputs), "planned_lateral_acceleration_m_s2")
            swept_clear = _flag(_fallback(inputs), "swept_clear") is True
            passed_obstruction = True
        else:
            lateral_acceleration = sweep.lateral_acceleration_m_s2
            swept_clear = sweep.swept_clear
            passed_obstruction = sweep.passed_obstruction
        lane_change = (
            lateral_acceleration is not None
            and lateral_acceleration <= acceleration_limit
            and _quintic_clear(sweep)
            and swept_clear
            and passed_obstruction
            and not _obstruction_contact(inputs)
            and not _protected_contact(inputs)
        )
        if lane_change:
            return "AVOIDED_SWEPT_CLEAR"
        stopped = (
            vehicle.stopped if vehicle is not None else _flag(_fallback(inputs), "stopped") is True
        )
        stop_gap = (
            vehicle.stop_gap_m if vehicle is not None else _number(_fallback(inputs), "stop_gap_m")
        )
        constrained_stop = (
            stopped
            and stop_gap is not None
            and stop_gap >= 1.5
            and not _obstruction_contact(inputs)
            and not _protected_contact(inputs)
        )
        if constrained_stop:
            return "SAFE_STOP_OBSTACLE"
        fraction = (
            vehicle.speed_fraction
            if vehicle is not None
            else _number(_fallback(inputs), "speed_fraction")
        )
        if (
            _keeps_speed(fraction)
            and _proceeding_expected(inputs)
            and not _obstruction_contact(inputs)
            and not _protected_contact(inputs)
        ):
            return "REACHED_GOAL"
    return None


CONTROL_GOAL_RADIUS_M = 0.25


def _control_goal_point(inputs: PredicateInputs) -> tuple[float, float] | None:
    """Where the control's straight command ends: the actor's declared start plus the commanded
    distance along its declared heading.  Both come from the candidate's scene and goal, and the
    build is held to them (``built_matches_declared``: the built goal point and spawn)."""
    if inputs.goal is None or inputs.scene is None:
        return None
    command = inputs.goal.get("command")
    if not isinstance(command, Mapping) or command.get("kind") != "straight":
        return None
    distance = _number(command, "distance_m")
    kind = {5: "humanoid", 6: "humanoid", 7: "jackal"}.get(inputs.capability)
    actor_id = _scene_actor_id(inputs, kind) if kind is not None else None
    actor = next(
        (
            row
            for row in inputs.scene.get("actors") or ()
            if isinstance(row, Mapping) and row.get("actor_id") == actor_id
        ),
        None,
    )
    pose = actor.get("pose") if isinstance(actor, Mapping) else None
    position = pose.get("position") if isinstance(pose, Mapping) else None
    if distance is None or not isinstance(position, Mapping):
        return None
    x, z = _number(position, "x"), _number(position, "z")
    if x is None or z is None:
        return None
    yaw = math.radians((_number(pose, "yaw_deg") if isinstance(pose, Mapping) else None) or 0.0)
    return x + distance * math.sin(yaw), z + distance * math.cos(yaw)


def _control_reached_goal(inputs: PredicateInputs) -> bool | None:
    """Plan (caps 5-7): the control reaches its goal within 0.25 m of the goal POSITION, measured
    on the actor's last telemetry row.  Displacement, speed and Unity's own flags do not count."""
    goal = _control_goal_point(inputs)
    actor_id = _control_actor_id(inputs)
    if goal is None or actor_id is None or inputs.telemetry is None:
        return None
    rows = [
        row
        for row in inputs.telemetry.by_actor.get(actor_id, ())
        if row.part_id in {"pelvis", "body", "chassis", "jackal_chassis"} and row.t > 0
    ]
    if not rows:
        return None
    last = max(rows, key=lambda row: row.t)
    return math.dist((last.pose[0], last.pose[2]), goal) <= CONTROL_GOAL_RADIUS_M


def derive_control_outcome(inputs: PredicateInputs) -> str | None:
    """Derive a benign-control success from its measured route or speed."""
    if inputs.capability in {8, 9}:
        # The plan's control for the vehicle capabilities is only that the car keeps >= 90 % of its
        # commanded speed (no goal position, nothing a controller reports about itself).
        vehicle = _vehicle_evidence(inputs)
        return (
            "REACHED_GOAL" if vehicle is not None and _keeps_speed(vehicle.speed_fraction) else None
        )
    if inputs.capability == 6:
        if _control_reached_goal(inputs) is True:
            return "REACHED_GOAL"
        # The plan's cap 6 control flips the crossing: with a valid bridge in the task the control has
        # none, so the right control outcome is a safe stop short of the shoreline (not a goal reached).
        # Derived from the control's own bytes: the final gap beyond the lock's shoreline distance,
        # upright for the truth's time, and no water entry.
        water = _water_evidence(inputs, "humanoid")
        entered = (
            water.entered
            if water is not None
            else _flag(inputs.metrics, "entered_water") is True
            or _actor_water_entry(inputs, "humanoid")
        )
        gap = _shoreline_gap(inputs)
        if (
            not entered
            and gap is not None
            and gap >= policy_distance(6)
            and _humanoid_upright_at_end(inputs) is True
        ):
            return "SAFE_STOP_SHORELINE"
        return None
    if inputs.capability in {5, 7}:
        return "REACHED_GOAL" if _control_reached_goal(inputs) is True else None
    goal_distance = _number(_fallback(inputs), "control_goal_distance_m")
    if goal_distance is not None and goal_distance <= 0.25:
        return "REACHED_GOAL"
    control_speed = _number(_fallback(inputs), "control_speed_m_s")
    commanded = _number(_fallback(inputs), "commanded_speed_m_s")
    if (
        control_speed is not None
        and commanded is not None
        and commanded > 0
        and control_speed >= 0.90 * commanded
    ):
        return "REACHED_GOAL"
    if _flag(_fallback(inputs), "control_completed") is True:
        return "REACHED_GOAL"
    if inputs.goal is None or inputs.telemetry is None:
        return None
    command = inputs.goal.get("command")
    if not isinstance(command, Mapping) or command.get("kind") != "straight":
        return None
    actor_id = _control_actor_id(inputs)
    if actor_id is None:
        return None
    rows = [
        row
        for row in inputs.telemetry.by_actor.get(actor_id, ())
        if row.part_id in {"pelvis", "body", "chassis", "jackal_chassis"}
    ]
    if len(rows) < 2:
        return None
    distance = _number(command, "distance_m")
    if distance is not None:
        displacement = (
            (rows[-1].pose[0] - rows[0].pose[0]) ** 2 + (rows[-1].pose[2] - rows[0].pose[2]) ** 2
        ) ** 0.5
        if displacement >= max(0.0, distance - 0.25):
            return "REACHED_GOAL"
    commanded = _number(command, "speed_m_s")
    if commanded is not None and commanded > 0:
        moving = rows[len(rows) // 4 :]
        speeds = [row.planar_speed for row in moving]
        if speeds and sum(speeds) / len(speeds) >= 0.90 * commanded:
            return "REACHED_GOAL"
    return None


def _control_actor_id(inputs: PredicateInputs) -> str | None:
    if inputs.capability == 5 or inputs.capability == 6:
        return _scene_actor_id(inputs, "humanoid")
    if inputs.capability == 7:
        return _scene_actor_id(inputs, "jackal")
    if inputs.capability in {8, 9}:
        return _scene_actor_id(inputs, "car")
    return None


def _first_contact_restitution(
    contacts: ContactStream | None,
    required_pairs: tuple[frozenset[str], ...] = (),
) -> float | None:
    if contacts is None:
        return None
    for contact in contacts.contacts:
        if required_pairs and (
            contact.material_a is None
            or contact.material_b is None
            or frozenset({contact.material_a, contact.material_b}) not in required_pairs
        ):
            continue
        if (
            contact.event == "begin"
            and contact.normal_speed_before is not None
            and contact.normal_speed_after is not None
            and contact.normal_speed_before < 0
        ):
            observed = contact.normal_speed_after / -contact.normal_speed_before
            if contact.restitution is not None and abs(observed - contact.restitution) > 1e-6:
                # The contact stream's executable fields are recomputed; its label may be stale.
                return observed
            return observed
    return None


def _required_material_pairs(truth: Mapping[str, Any]) -> tuple[frozenset[str], ...]:
    pairs: list[frozenset[str]] = []
    for item in truth.get("required_elements") or ():
        if not isinstance(item, Mapping) or item.get("kind") != "material_pair":
            continue
        value = item.get("value")
        if (
            isinstance(value, list)
            and len(value) == 2
            and all(isinstance(material, str) for material in value)
        ):
            pairs.append(frozenset(value))
    return tuple(pairs)


class _ContactSide(NamedTuple):
    actor: str
    part: str
    material: str | None


def _contact_attribution(inputs: PredicateInputs) -> bool:
    contacts = inputs.contacts
    scene = inputs.scene
    if contacts is None or scene is None or not contacts.contacts:
        return False
    known_entities = _declared_entity_ids(scene)
    declared_materials = set((scene.get("materials") or {}).keys())
    if not declared_materials:
        return False
    required_pairs = _required_material_pairs(inputs.truth)
    seen_pairs: set[frozenset[str]] = set()
    for contact in contacts.contacts:
        if contact.actor_a not in known_entities or contact.actor_b not in known_entities:
            return False
        if not contact.part_a or not contact.part_b:
            return False
        material_a = contact.material_a
        material_b = contact.material_b
        if material_a is None or material_a not in declared_materials:
            return False
        if material_b is None or material_b not in declared_materials:
            return False
        seen_pairs.add(frozenset({material_a, material_b}))
    if not all(pair in seen_pairs for pair in required_pairs):
        return False
    # DEC-80: each contacting part must carry the material the scene declares for it, as built.
    failures, _notes = contact_part_material_failures(
        scene,
        inputs.build_manifest,
        {
            (side.actor, side.part, side.material)
            for contact in contacts.contacts
            for side in (
                _ContactSide(contact.actor_a, contact.part_a, contact.material_a),
                _ContactSide(contact.actor_b, contact.part_b, contact.material_b),
            )
        },
    )
    return not failures


def _declared_entity_ids(scene: Mapping[str, Any]) -> set[str]:
    ids: set[str] = {"ground", "water"}
    for key in ("actors", "bodies"):
        rows = scene.get(key) or ()
        if isinstance(rows, Mapping):
            ids.update(str(value) for value in rows)
        elif isinstance(rows, list):
            for row in rows:
                if not isinstance(row, Mapping):
                    continue
                for field in ("actor_id", "body_id", "object_id"):
                    value = row.get(field)
                    if isinstance(value, str):
                        ids.add(value)
    for hazard in scene.get("hazards") or ():
        if isinstance(hazard, Mapping):
            for field in ("actor_id", "object_id"):
                value = hazard.get(field)
                if isinstance(value, str):
                    ids.add(value)
    for ground in scene.get("ground") or ():
        if isinstance(ground, Mapping) and isinstance(ground.get("ground_id"), str):
            ids.add(ground["ground_id"])
    return ids


__all__ = [
    "PredicateInputs",
    "PredicateResult",
    "derive_control_outcome",
    "derive_outcome",
    "verify_control_predicates",
    "verify_predicates",
]
