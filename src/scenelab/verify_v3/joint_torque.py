"""The humanoid's joint torques against the preregistered limits (docs/stage31/humanoid_limits.md).

The limits are the lock's ``humanoid_joint_torque_limits_nm`` (hip 260, knee 240, ankle 160, shoulder
pitch / abduction / axial 55 / 45 / 45, elbow 45, wrist 20 N m), never anything from the manifest or
the scene.  What counts is the TOTAL applied torque of a joint: a drive and an added joint force are
separate inputs and the sum is what moves the joint (senior S2's audit found sums up to twice the
limit before lane B clamped the total).  The audit rows carry, per step and per joint group
(``hip_l``, ``knee_r``, ...):

* ``joint_torque_nm`` - the clamped total the controller commands;
* ``joint_torque_readback_nm`` - the solver's read-back (drive + joint force) per degree of
  freedom, the evidence that the clamp held (the norm over the group's driven axes is judged, see ``READBACK_AXES``; an all-zero read-back with a nonzero command is a dead read-back and fails);
* ``joint_torque_preclamp_nm`` - what the unclamped gait asked for, reported as a metric, never a
  failure (the clamp is the control).

A step exceeds when any commanded total or read-back magnitude is above ``limit * (1 + tol)``.  A
group the lock has no limit for is a failure, not a pass.  The joints the audit does not log (the
arms until lane B adds them) are listed, so the report says what was not covered.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Final

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.humanoid import HumanoidAudit
from scenelab.verify_v3.thresholds import joint_torque_limits_nm

# a commanded torque above this with a read-back of exactly zero for the whole run is a dead read-back
DEAD_READBACK_COMMAND_NM: Final = 1.0

# the group name (hip_l, shoulder_pitch_r, ...) -> the lock's limit key
_SIDES = ("_l", "_r")


# Which entries of a group's read-back list are the torque the limit is on.  The lists are cut from
# articulation-wide vectors (lane B): the hip is spherical with 3 entries [pitch, yaw, z], of which
# pitch and yaw are driven and z is held; the shoulder has 3 entries [pitch, axial, abduction] and the
# three shoulder groups carry the same list, each judged on its own axis; knee, ankle, elbow and wrist
# have one.  An undriven axis can read a few N m of constraint force, which is not an actuator
# torque, so it is not part of any limit.
READBACK_AXES: Final[dict[str, tuple[int, ...]]] = {
    "hip": (0, 1),
    "knee": (0,),
    "ankle": (0,),
    "elbow": (0,),
    "wrist": (0,),
    "shoulder_pitch": (0,),
    "shoulder_axial": (1,),
    "shoulder_abduction": (2,),
}


def limit_key(group: str) -> str:
    for side in _SIDES:
        if group.endswith(side):
            return group[: -len(side)]
    return group


@dataclass
class JointTorqueResult:
    logged: bool = False
    steps: int = 0
    groups: tuple[str, ...] = ()
    unknown_groups: list[str] = field(default_factory=list)
    exceed_steps: dict[str, int] = field(default_factory=dict)
    max_ratio: float = 0.0
    max_ratio_group: str = ""
    preclamp_excess_max_nm: float = 0.0
    uncovered: tuple[str, ...] = ()
    dead_readback: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return (
            self.logged
            and not self.unknown_groups
            and not self.exceed_steps
            and not self.dead_readback
        )


def joint_torque_findings(audit: HumanoidAudit | None) -> JointTorqueResult:
    result = JointTorqueResult()
    if audit is None:
        return result
    limits = joint_torque_limits_nm()
    tolerance = float(THRESHOLDS["humanoid_joint_torque_relative_tolerance"])
    seen: set[str] = set()
    seen_yaw: set[str] = set()
    read_max: dict[str, float] = {}
    command_max: dict[str, float] = {}
    for step in audit.steps:
        totals = step.joint_torque_nm
        readback = step.joint_torque_readback_nm
        if totals is None and readback is None:
            continue
        result.logged = True
        result.steps += 1
        values: dict[str, list[float]] = {}
        for group, value in (totals or {}).items():
            values.setdefault(group, []).append(abs(value))
            command_max[group] = max(command_max.get(group, 0.0), abs(value))
        for group, dofs in (readback or {}).items():
            # The limit is on the TOTAL torque of the joint: the norm over its driven axes (the hip
            # is spherical; its pitch cap is sqrt(260^2 - 80^2) and its yaw cap 80, so the norm is
            # at most 260 by construction).  A list too short for its axes is a failure.
            axes = READBACK_AXES.get(limit_key(group))
            if axes is None or max(axes) >= len(dofs):
                if group not in result.unknown_groups:
                    result.unknown_groups.append(group)
                continue
            norm = math.sqrt(sum(dofs[axis] ** 2 for axis in axes))
            if limit_key(group) == "hip":
                # the yaw axis has a limit of its own (read-back index 1; the command column is
                # the pitch axis total only)
                yaw_limit = limits.get("hip_yaw")
                if yaw_limit is None:
                    if f"{group}:yaw" not in result.unknown_groups:
                        result.unknown_groups.append(f"{group}:yaw")
                elif abs(dofs[1]) / yaw_limit > 1.0 + tolerance:
                    name = f"{group}:yaw"
                    result.exceed_steps[name] = result.exceed_steps.get(name, 0) + 1
                seen_yaw.add("hip_yaw")
            values.setdefault(group, []).append(norm)
            read_max[group] = max(read_max.get(group, 0.0), norm)
        for group, magnitudes in values.items():
            seen.add(group)
            limit = limits.get(limit_key(group))
            if limit is None:
                if group not in result.unknown_groups:
                    result.unknown_groups.append(group)
                continue
            ratio = max(magnitudes) / limit
            if ratio > result.max_ratio:
                result.max_ratio, result.max_ratio_group = ratio, group
            if ratio > 1.0 + tolerance:
                result.exceed_steps[group] = result.exceed_steps.get(group, 0) + 1
        for group, pre in (step.joint_torque_preclamp_nm or {}).items():
            limit = limits.get(limit_key(group))
            if limit is not None:
                result.preclamp_excess_max_nm = max(result.preclamp_excess_max_nm, abs(pre) - limit)
    # A read-back that is zero for the whole run while the command was not is a dead read-back, not
    # a torque of zero: the evidence that the clamp held is missing.
    result.dead_readback = sorted(
        group
        for group in read_max
        if read_max[group] == 0.0 and command_max.get(group, 0.0) > DEAD_READBACK_COMMAND_NM
    )
    result.groups = tuple(sorted(seen))
    covered = {limit_key(group) for group in seen} | seen_yaw
    result.uncovered = tuple(sorted(set(limits) - covered))
    return result


__all__ = ["JointTorqueResult", "joint_torque_findings", "limit_key"]
