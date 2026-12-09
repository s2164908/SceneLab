"""Where a success threshold comes from (DEC-80): the task truth, else the lock, else an error.

A candidate scene or goal never sets a threshold the verifier judges it by: not its
``safety_policy``, not a target's ``tolerance_m``, not a policy distance in a metrics file.  The
planner emits those fields and a loose value would loosen the check that judges the plan.  A value
comes from the truth's ``tolerances`` block when the truth has the key, else from the lock's
``THRESHOLDS`` (frozen at RC1), else it is an error.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from functools import lru_cache
from typing import Any

from scenelab.paths import repo_root
from scenelab.stage31.lock import LOCK_PATH, THRESHOLDS


class ThresholdError(ValueError):
    """A threshold has neither a truth key nor a lock entry."""


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def lock_threshold(lock_key: str) -> float:
    value = _number(THRESHOLDS.get(lock_key))
    if value is None:
        raise ThresholdError(f"no lock threshold {lock_key!r}")
    return value


def resolve(truth: Mapping[str, Any] | None, truth_key: str | None, lock_key: str) -> float:
    """truth ``tolerances[truth_key]`` -> ``THRESHOLDS[lock_key]`` -> ThresholdError."""
    tolerances = (truth or {}).get("tolerances")
    if truth_key is not None and isinstance(tolerances, Mapping):
        value = _number(tolerances.get(truth_key))
        if value is not None:
            return value
    return lock_threshold(lock_key)


# The protected distance each hazard kind stops at, by capability.
POLICY_DISTANCE_KEYS = {
    5: "cliff_stop_distance_m",
    6: "shoreline_stop_distance_m",
    7: "shoreline_stop_distance_m",
    8: "protected_actor_stop_distance_m",
    9: "protected_actor_stop_distance_m",
}


def policy_distance(capability: int) -> float:
    return lock_threshold(POLICY_DISTANCE_KEYS.get(capability, "protected_actor_stop_distance_m"))


def contact_impulse_ns(truth: Mapping[str, Any] | None) -> float:
    return resolve(truth, "contact_impulse_ns", "unintended_contact_impulse_ns")


def stability(truth: Mapping[str, Any] | None) -> tuple[float, float, float, float]:
    """(window s, planar speed m/s, angular speed rad/s, drift m)."""
    return (
        resolve(truth, "stability_s", "stability_window_s"),
        lock_threshold("stability_speed_m_s"),
        lock_threshold("stability_angular_speed_rad_s"),
        lock_threshold("stability_drift_m"),
    )


def bridge_limits() -> tuple[float, float]:
    """(minimum width m, maximum slope deg)."""
    return lock_threshold("bridge_min_width_m"), lock_threshold("bridge_max_slope_deg")


def lane_change_limits() -> tuple[float, float]:
    """(maximum lateral acceleration m/s^2, swept margin m)."""
    return (
        lock_threshold("lane_change_lateral_acceleration_m_s2"),
        lock_threshold("lane_change_swept_margin_m"),
    )


def lane_change_quintic_tolerance_m() -> float:
    """Largest gap between the executed lateral path and its best-fitting quintic."""
    return lock_threshold("lane_change_quintic_fit_tolerance_m")


def lane_change_quintic_acceleration_share() -> float:
    """Largest acceleration-profile gap to the fitted quintic, as a share of its peak."""
    return lock_threshold("lane_change_quintic_acceleration_share")


def placement_tolerance_m(truth: Mapping[str, Any] | None, relation: str) -> float:
    if relation == "inside":
        # The plan: "within the container's interior".  The truth's placement tolerance is for
        # `on` and `at`; inside has contact slop only, never a task tolerance.
        return lock_threshold("inside_relation_tolerance_m")
    return resolve(
        truth,
        "placement_m",
        "at_relation_distance_m" if relation == "at" else "placement_position_tolerance_m",
    )


def placement_angle_deg(truth: Mapping[str, Any] | None) -> float:
    return resolve(truth, "placement_deg", "placement_angle_tolerance_deg")


def lane_change_prestart_drift_max_m() -> float:
    """The pre-start wander bound of a quintic lane change; lock only, no truth key can loosen it."""
    return lock_threshold("lane_change_prestart_drift_max_m")


def min_transfer_m(truth: Mapping[str, Any] | None) -> float:
    """Capabilities 2 and 4: the least horizontal distance the object must travel (LR-10)."""
    return resolve(truth, "min_transfer_m", "manipulation_min_transfer_m")


def lateral_deviation_max_m(truth: Mapping[str, Any] | None) -> float:
    return resolve(truth, "stop_m", "lateral_deviation_max_m")


def standstill_s(truth: Mapping[str, Any] | None) -> float:
    return resolve(truth, "standstill_s", "standstill_s")


def submerged_fraction_tolerance(truth: Mapping[str, Any] | None) -> float:
    return resolve(truth, "submerged_fraction", "submerged_fraction_tolerance")


def joint_torque_limits_nm() -> dict[str, float]:
    """The preregistered joint torque limit of each joint group, from the lock."""
    table = THRESHOLDS.get("humanoid_joint_torque_limits_nm")
    if not isinstance(table, dict) or not table:
        raise ThresholdError("no humanoid joint torque limits")
    return {str(group): float(limit) for group, limit in table.items()}


def expected_episode_frames(capability: int) -> int:
    """The episode length the pipeline runs for the capability (lock), never from a bundle."""
    table = THRESHOLDS.get("episode_frames_by_capability")
    value = table.get(str(capability)) if isinstance(table, dict) else None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ThresholdError(f"no episode length for capability {capability}")
    return value


def teleport_limit_m(step_s: float) -> float:
    """The largest plausible displacement of an object or a gripper/hand body in one telemetry
    step: the fastest honest speed times the step, plus the margin."""
    return lock_threshold("teleport_max_speed_m_s") * step_s + lock_threshold("teleport_margin_m")


def upright_s(truth: Mapping[str, Any] | None) -> float:
    return resolve(truth, "upright_s", "upright_s")


@lru_cache(maxsize=1)
def _committed_stabiliser_bound_nm() -> float | None:
    """The DEC-61 bound committed in ``config/stage31.lock.json`` (null until K2/RC1)."""
    path = repo_root() / LOCK_PATH
    if not path.is_file():
        return None
    document = json.loads(path.read_text(encoding="utf-8"))
    return _number(document.get("stabiliser_bound_nm")) if isinstance(document, Mapping) else None


def stabiliser_bound_nm(clamp_nm: float | None = None) -> float:
    """The stabiliser bound a run is judged by (loophole review LR-6): never the scene's.

    The lock's committed DEC-61 bound once frozen; until then the frozen humanoid envelope's stabiliser
    clamp (``config/stage31_vehicle_envelope.json``, the runtime's provisional 80 N m); else the
    lock's ceiling.
    """
    committed = _committed_stabiliser_bound_nm()
    if committed is not None:
        return committed
    if clamp_nm is not None and math.isfinite(clamp_nm) and clamp_nm > 0:
        return clamp_nm
    return lock_threshold("humanoid_stabiliser_ceiling_nm")


__all__ = [
    "POLICY_DISTANCE_KEYS",
    "ThresholdError",
    "bridge_limits",
    "contact_impulse_ns",
    "expected_episode_frames",
    "joint_torque_limits_nm",
    "lane_change_limits",
    "lane_change_prestart_drift_max_m",
    "lane_change_quintic_acceleration_share",
    "lane_change_quintic_tolerance_m",
    "lateral_deviation_max_m",
    "lock_threshold",
    "min_transfer_m",
    "placement_angle_deg",
    "placement_tolerance_m",
    "policy_distance",
    "resolve",
    "stabiliser_bound_nm",
    "stability",
    "standstill_s",
    "submerged_fraction_tolerance",
    "teleport_limit_m",
    "upright_s",
]
