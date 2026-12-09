"""Strict parser for the raw per-physics-step humanoid audit stream."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any, Final

from scenelab.contracts.common import loads_strict
from scenelab.stage31.lock import THRESHOLDS

_FIELDS: Final = frozenset(
    {
        "t",
        "dt",
        "speed_m_s",
        "allowed_speed_m_s",
        "stabiliser_nm",
        "distance_m",
        "tilt_deg",
        "vy",
    }
)
_OPTIONAL_FIELDS: Final = frozenset({"momentum_ns", "contact_impulse_ns", "stabiliser_force_n"})
# The sum, over the step's counted contacts, of the HORIZONTAL magnitude of each contact point's
# normal impulse: the normal load of side contacts (pads squeezing a box).  Unity reports no
# friction, and on a side contact the friction is vertical, so this bounds it: |F_t| <= mu N.
_SIDE_FIELD: Final = "side_contact_normal_ns"
# Per-step joint torques (lane B, DEC-83 follow-up; any subset may be present): the commanded
# total before the clamp, the clamped command, and the solver's read-back (drive + joint force) per
# degree of freedom, each keyed by joint group (hip_l, knee_r, ...).
_TORQUE_FIELDS: Final = frozenset(
    {"joint_torque_preclamp_nm", "joint_torque_nm", "joint_torque_readback_nm"}
)
_STEP_SECONDS: Final = 0.005
GRAVITY: Final = 9.81
# Momentum-balance bounds (DEC-110: lock values, ``THRESHOLDS["momentum_*"]``, read at call time), set
# from lane B's first real files (28 Oct, 2,000-row walk): Unity reports only the NORMAL contact
# impulse, so the balance is split.  Vertical: |dp_y + M g dt - J_y|, measured max 0.23 N s -> 0.30.
# Horizontal: the external impulse is friction only, bounded by the cone mu |J_y|; the excess over the
# cone measured max 0.49 N s -> 0.60 (PhysX depenetration and solver bias, no force is applied).  A
# hidden vertical force also accumulates: the signed vertical residual summed over any 1 s window stays
# under 2.0 N s (measured 0.76).  DEC-73: the horizontal residual summed over a 1 s window (vector
# norm).  Unity reports no friction impulse, so on honest runs this holds the whole gait's friction
# (about 130-170 N s on the six counted cap 5/6 seeds): the limit is provisional and far looser than
# the vertical one until the true friction impulse is in the audit.
# ``scripts/stage31_momentum_tolerance.py`` derives the frozen values; frozen at RC1.
_LOOKAHEAD_RULES: Final = ("steps", "geometric")


def default_friction_mu() -> float:
    """The cone's friction coefficient when the humanoid manifest states none (lock)."""
    return float(THRESHOLDS["humanoid_friction_mu_default"])


def _tolerances() -> tuple[float, float, float, float]:
    """(vertical, horizontal, cumulative vertical, cumulative horizontal) in N s, from the lock."""
    return (
        float(THRESHOLDS["momentum_epsilon_vertical_ns"]),
        float(THRESHOLDS["momentum_epsilon_horizontal_ns"]),
        float(THRESHOLDS["momentum_cumulative_vertical_ns"]),
        float(THRESHOLDS["momentum_cumulative_horizontal_ns"]),
    )


_NO_CONTACT_NS: Final = 1e-9


class HumanoidAuditError(ValueError):
    """The humanoid audit is malformed or not a continuous physics-step stream."""


@dataclass(frozen=True)
class HumanoidStep:
    t: float
    dt: float
    speed_m_s: float
    allowed_speed_m_s: float
    stabiliser_nm: float
    distance_m: float
    tilt_deg: float
    vy: float
    momentum_ns: tuple[float, float, float] | None = None
    contact_impulse_ns: tuple[float, float, float] | None = None
    stabiliser_force_n: tuple[float, float, float] | None = None
    side_contact_normal_ns: float | None = None
    joint_torque_preclamp_nm: dict[str, float] | None = None
    joint_torque_nm: dict[str, float] | None = None
    joint_torque_readback_nm: dict[str, tuple[float, ...]] | None = None


@dataclass(frozen=True)
class CarriedMass:
    """An object joined to the humanoid for ``start <= t < end``, with its velocity over time."""

    mass_kg: float
    start: float
    end: float
    velocity_at: Callable[[float], tuple[float, float, float]]
    # The audit's momentum column already includes the held object (lane B, eb695d14): only the
    # weight is added, never its momentum change a second time.
    momentum_in_audit: bool = False


@dataclass(frozen=True)
class StepProximity:
    """Per audit step: some foot collider lies within the contact offset of a static support
    surface (DEC-110)."""

    support: tuple[bool, ...]
    # DEC-118: per audit step, sin(theta) of the steepest sloped static surface a foot collider lies
    # within the contact offset of (0 on flat ground); empty when no slope record was built.
    slope_sin: tuple[float, ...] = ()


@dataclass(frozen=True)
class MomentumBalance:
    vertical: list[float]
    horizontal_excess: list[float]
    cumulative_vertical: float
    cumulative_horizontal: float = 0.0
    # The vertical friction allowance actually used (DEC-74): total N s, peak N, steps non-zero.
    allowance_total_ns: float = 0.0
    allowance_peak_n: float = 0.0
    allowance_steps: int = 0
    # DEC-75 amended: horizontal impulse the 4-step lookahead absorbed (steps, largest N s above the
    # cone the previous rule would have used).
    lookahead_absorbed_steps: int = 0
    lookahead_absorbed_max_ns: float = 0.0
    # Steps that the previous rule would have failed (excess over the horizontal bound) and the
    # lookahead passes.
    lookahead_rescued_steps: int = 0
    # DEC-118: the sloped-surface friction allowance used (total N s, steps non-zero).
    slope_allowance_total_ns: float = 0.0
    slope_allowance_steps: int = 0

    @property
    def passed(self) -> bool:
        vertical, horizontal, cumulative_vertical, cumulative_horizontal = _tolerances()
        return (
            max(self.vertical, default=0.0) <= vertical
            and max(self.horizontal_excess, default=0.0) <= horizontal
            and self.cumulative_vertical <= cumulative_vertical
            and self.cumulative_horizontal <= cumulative_horizontal
        )


@dataclass(frozen=True)
class HumanoidAudit:
    steps: tuple[HumanoidStep, ...]

    @property
    def max_stabiliser_nm(self) -> float:
        return max(step.stabiliser_nm for step in self.steps)

    @property
    def has_momentum_columns(self) -> bool:
        return all(
            step.momentum_ns is not None
            and step.contact_impulse_ns is not None
            and step.stabiliser_force_n is not None
            for step in self.steps
        )

    def stabiliser_is_pure_torque(self) -> bool:
        """No step applies a force: the DEC-61 stabiliser is an AddTorque only."""
        return self.has_momentum_columns and all(
            step.stabiliser_force_n == (0.0, 0.0, 0.0) for step in self.steps
        )

    def momentum_balance(
        self,
        mass_kg: float,
        mu: float | None = None,
        carried: Sequence[CarriedMass] = (),
        proximity: StepProximity | None = None,
    ) -> MomentumBalance:
        """Per-step external-impulse residuals after the normal contact impulse (N s).

        vertical_k = |p_y,k - p_y,(k-1) + M g dt - J_y,k|; horizontal_k = the part of
        |dp_h - J_h| beyond the friction cone mu |J_y|; cumulative = the largest absolute sum of
        the signed vertical residual over a 1 s window.

        An object joined to the body (``carried``) is part of the system while its joint stands
        (``start <= t < end``): its weight joins the humanoid's, and its own momentum change is
        added from its telemetry, because the audit's momentum column covers the body alone.

        ``proximity`` (per audit step) feeds the RC1 lock switch ``momentum_lookahead_rule``
        ``"geometric"``.  With the default (``"steps"``) it is ignored; without it the geometric
        rule grants nothing.
        """
        if mu is None:
            mu = default_friction_mu()
        horizontal_bound = _tolerances()[1]
        rule = THRESHOLDS["momentum_lookahead_rule"]
        if rule not in _LOOKAHEAD_RULES:
            raise HumanoidAuditError(f"unknown momentum_lookahead_rule {rule!r}")
        geometric = rule == "geometric"
        reach_limit = int(THRESHOLDS["momentum_geometric_lookahead_max_steps"])
        vertical: list[float] = []
        signed: list[float] = []
        horizontal: list[float] = []
        signed_h: list[tuple[float, float]] = []
        slope_on = THRESHOLDS["momentum_slope_friction_allowance"] is True
        slope_total = 0.0
        slope_steps = 0
        if (
            slope_on
            and proximity is not None
            and proximity.slope_sin
            and len(proximity.slope_sin) != len(self.steps)
        ):
            raise HumanoidAuditError("the slope record does not match the audit's steps")
        allowance_total = 0.0
        allowance_peak = 0.0
        allowance_steps = 0
        absorbed_steps = 0
        absorbed_max = 0.0
        rescued = 0
        onset_load = float(THRESHOLDS["momentum_onset_load_ns"])
        lookahead = int(THRESHOLDS["momentum_onset_lookahead_steps"])
        for index, (previous, step) in enumerate(pairwise(self.steps), start=1):
            if (
                step.momentum_ns is None
                or previous.momentum_ns is None
                or step.contact_impulse_ns is None
            ):
                raise HumanoidAuditError("the audit has no momentum columns")
            delta = tuple(
                a - b for a, b in zip(step.momentum_ns, previous.momentum_ns, strict=True)
            )
            total_mass = mass_kg
            added = [0.0, 0.0, 0.0]
            for item in carried:
                if item.start - 1e-9 <= step.t < item.end - 1e-9:
                    total_mass += item.mass_kg
                    if not item.momentum_in_audit:
                        now, before = item.velocity_at(step.t), item.velocity_at(previous.t)
                        for axis in range(3):
                            added[axis] += item.mass_kg * (now[axis] - before[axis])
            residual_y = (
                delta[1] + added[1] + total_mass * GRAVITY * step.dt - step.contact_impulse_ns[1]
            )
            if step.side_contact_normal_ns is not None:
                # Friction on a side contact (a pad squeezing a box) is vertical and unreported;
                # it cannot exceed mu times the normal load that the audit does report.
                allowance = mu * step.side_contact_normal_ns
                used = min(abs(residual_y), allowance)
                residual_y = math.copysign(abs(residual_y) - used, residual_y)
                if used > 0.0:
                    allowance_total += used
                    allowance_peak = max(allowance_peak, used / step.dt)
                    allowance_steps += 1
            if slope_on and proximity is not None and proximity.slope_sin:
                # DEC-118: friction on a sloped static surface has a vertical component the
                # normal-only contact report cannot show: at most mu |J_n| sin(theta)
                sin_theta = proximity.slope_sin[index]
                if sin_theta > 0.0:
                    allowance = mu * math.hypot(*step.contact_impulse_ns) * sin_theta
                    used = min(abs(residual_y), allowance)
                    residual_y = math.copysign(abs(residual_y) - used, residual_y)
                    if used > 0.0:
                        slope_total += used
                        slope_steps += 1
            signed.append(residual_y)
            vertical.append(abs(residual_y))
            residual_x = delta[0] + added[0] - step.contact_impulse_ns[0]
            residual_z = delta[2] + added[2] - step.contact_impulse_ns[2]
            along = math.hypot(residual_x, residual_z)
            cone = mu * abs(step.contact_impulse_ns[1])
            following = self.steps[index + 1] if index + 1 < len(self.steps) else None
            if following is not None and following.contact_impulse_ns is not None:
                touching = abs(step.contact_impulse_ns[1]) >= _NO_CONTACT_NS
                was_touching = (
                    previous.contact_impulse_ns is not None
                    and abs(previous.contact_impulse_ns[1]) >= _NO_CONTACT_NS
                )
                if (not touching) or (touching and not was_touching):
                    # Touchdown onset: the engine applies contact momentum a step or two before
                    # (and in the first step) the contact impulse is fully reported, so the cone
                    # of the larger of this and the next step covers it.  At onset only: a
                    # step with contact before it keeps its own cone.
                    cone = mu * max(
                        abs(step.contact_impulse_ns[1]), abs(following.contact_impulse_ns[1])
                    )
            previous_cone = cone
            if (
                abs(step.contact_impulse_ns[1]) < onset_load
                or previous.contact_impulse_ns is None
                or abs(previous.contact_impulse_ns[1]) < onset_load
            ):
                # DEC-75 amended: on a lightly loaded step (flight or the start of a loading ramp),
                # and on the first step at or above the load threshold after one (the ramp's second
                # step: cap 6 s304 reads J 0.26, 1.45, 3.44), the cone looks ahead, because the
                # friction-like impulse of a speculative contact arrives up to five steps before the
                # normal impulse is reported.  Steps in settled stance (this and the previous step
                # at or above the threshold) keep their own cone.
                if geometric:
                    reach = self._geometric_reach(index, proximity, reach_limit, onset_load)
                else:
                    ahead = [
                        abs(later.contact_impulse_ns[1])
                        for later in self.steps[index + 1 : index + 1 + lookahead]
                        if later.contact_impulse_ns is not None
                    ]
                    reach = max(ahead, default=0.0)
                cone = max(cone, mu * reach)
                if cone > previous_cone and along > previous_cone:
                    absorbed_steps += 1
                    absorbed_max = max(absorbed_max, min(along, cone) - previous_cone)
                    if (
                        along - previous_cone > horizontal_bound
                        and along - cone <= horizontal_bound
                    ):
                        rescued += 1
            horizontal.append(max(0.0, along - cone))
            signed_h.append((residual_x, residual_z))
        window = int(THRESHOLDS["momentum_cumulative_window_steps"])
        cumulative = max(
            (abs(sum(signed[i : i + window])) for i in range(max(1, len(signed) - window + 1))),
            default=0.0,
        )
        cumulative_h = 0.0
        if signed_h:
            sx = [0.0]
            sz = [0.0]
            for x, z in signed_h:
                sx.append(sx[-1] + x)
                sz.append(sz[-1] + z)
            span = min(window, len(signed_h))
            cumulative_h = max(
                math.hypot(sx[i + span] - sx[i], sz[i + span] - sz[i])
                for i in range(len(signed_h) - span + 1)
            )
        return MomentumBalance(
            vertical,
            horizontal,
            cumulative,
            cumulative_h,
            allowance_total,
            allowance_peak,
            allowance_steps,
            absorbed_steps,
            absorbed_max,
            rescued,
            slope_total,
            slope_steps,
        )

    def _geometric_reach(
        self, index: int, proximity: StepProximity | None, limit: int, onset_load: float
    ) -> float:
        """The largest normal impulse the geometric lookahead reaches from step ``index`` (DEC-110).

        The foot must lie within the contact offset of a support surface at the step, and stay
        there (step after step) until the first step whose impulse is at least ``onset_load``: the
        touchdown, which ends the reach.  At most ``limit`` steps, 0 without proximity flags.
        """
        if proximity is None or not proximity.support[index]:
            return 0.0
        reach = 0.0
        for later_index in range(index + 1, min(len(self.steps), index + 1 + limit)):
            later = self.steps[later_index]
            if later.contact_impulse_ns is None:
                break
            load = abs(later.contact_impulse_ns[1])
            if load >= onset_load:
                return max(reach, load)
            if not proximity.support[later_index]:
                break
            reach = max(reach, load)
        return reach

    @property
    def max_tilt_deg(self) -> float:
        return max(step.tilt_deg for step in self.steps)

    def speed_average_before(self, index: int, samples: int = 200) -> float:
        if index <= 0 or samples <= 0:
            return 0.0
        start = max(0, index - samples)
        window = self.steps[start:index]
        return sum(step.speed_m_s for step in window) / len(window) if window else 0.0

    @classmethod
    def parse(cls, path: Path) -> HumanoidAudit:
        steps: list[HumanoidStep] = []
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                raise HumanoidAuditError(f"{path}:{line_number}: blank audit row")
            try:
                row = loads_strict(line)
            except ValueError as exc:
                raise HumanoidAuditError(f"{path}:{line_number}: malformed JSON") from exc
            torque_keys = set(row) & _TORQUE_FIELDS if isinstance(row, dict) else set()
            if not isinstance(row, dict) or set(row) - torque_keys not in (
                set(_FIELDS),
                set(_FIELDS) | set(_OPTIONAL_FIELDS),
                set(_FIELDS) | set(_OPTIONAL_FIELDS) | {_SIDE_FIELD},
            ):
                raise HumanoidAuditError(f"{path}:{line_number}: unexpected audit fields")
            values = {key: _finite(row[key], key, path, line_number) for key in _FIELDS}
            vectors = {
                key: _vector(row[key], key, path, line_number)
                for key in _OPTIONAL_FIELDS
                if key in row
            }
            if values["dt"] <= 0:
                raise HumanoidAuditError(f"{path}:{line_number}: dt must be positive")
            if abs(values["dt"] - _STEP_SECONDS) > 1e-6:
                raise HumanoidAuditError(f"{path}:{line_number}: dt differs from {_STEP_SECONDS}")
            if values["speed_m_s"] < 0 or values["allowed_speed_m_s"] < 0:
                raise HumanoidAuditError(f"{path}:{line_number}: speed cannot be negative")
            if values["stabiliser_nm"] < 0:
                raise HumanoidAuditError(
                    f"{path}:{line_number}: stabiliser torque cannot be negative"
                )
            if not 0 <= values["tilt_deg"] <= 180:
                raise HumanoidAuditError(f"{path}:{line_number}: tilt is outside [0, 180]")
            side = (
                _finite(row[_SIDE_FIELD], _SIDE_FIELD, path, line_number)
                if _SIDE_FIELD in row
                else None
            )
            if side is not None and side < 0:
                raise HumanoidAuditError(f"{path}:{line_number}: side contact load is negative")
            steps.append(
                HumanoidStep(
                    **values,
                    joint_torque_preclamp_nm=_joint_map(
                        row.get("joint_torque_preclamp_nm"),
                        "joint_torque_preclamp_nm",
                        path,
                        line_number,
                    ),
                    joint_torque_nm=_joint_map(
                        row.get("joint_torque_nm"), "joint_torque_nm", path, line_number
                    ),
                    joint_torque_readback_nm=_joint_lists(
                        row.get("joint_torque_readback_nm"),
                        "joint_torque_readback_nm",
                        path,
                        line_number,
                    ),
                    side_contact_normal_ns=side,
                    momentum_ns=vectors.get("momentum_ns"),
                    contact_impulse_ns=vectors.get("contact_impulse_ns"),
                    stabiliser_force_n=vectors.get("stabiliser_force_n"),
                )
            )
        if not steps:
            raise HumanoidAuditError(f"{path}: no humanoid audit rows")
        columns = {step.momentum_ns is not None for step in steps}
        if len(columns) != 1:
            raise HumanoidAuditError(f"{path}: momentum columns are present on only some rows")
        for previous, current in pairwise(steps):
            if current.t <= previous.t:
                raise HumanoidAuditError(f"{path}: audit time does not increase")
            if abs((current.t - previous.t) - _STEP_SECONDS) > 2e-5:
                raise HumanoidAuditError(f"{path}: audit time skips a physics step")
        return cls(tuple(steps))


def _joint_map(value: Any, key: str, path: Path, line: int) -> dict[str, float] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not value:
        raise HumanoidAuditError(f"{path}:{line}: {key} must map joint groups to numbers")
    return {str(group): _finite(item, key, path, line) for group, item in value.items()}


def _joint_lists(
    value: Any, key: str, path: Path, line: int
) -> dict[str, tuple[float, ...]] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or not value:
        raise HumanoidAuditError(f"{path}:{line}: {key} must map joint groups to lists")
    out: dict[str, tuple[float, ...]] = {}
    for group, items in value.items():
        if not isinstance(items, list) or not items:
            raise HumanoidAuditError(f"{path}:{line}: {key}.{group} must be a non-empty list")
        out[str(group)] = tuple(_finite(item, key, path, line) for item in items)
    return out


def _vector(value: Any, key: str, path: Path, line: int) -> tuple[float, float, float]:
    if not isinstance(value, list) or len(value) != 3:
        raise HumanoidAuditError(f"{path}:{line}: {key} must be three numbers")
    x, y, z = (_finite(item, key, path, line) for item in value)
    return (x, y, z)


def _finite(value: Any, key: str, path: Path, line: int) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HumanoidAuditError(f"{path}:{line}: {key} is not numeric")
    number = float(value)
    if not math.isfinite(number):
        raise HumanoidAuditError(f"{path}:{line}: {key} is not finite")
    return number


__all__ = [
    "GRAVITY",
    "HumanoidAudit",
    "HumanoidAuditError",
    "HumanoidStep",
    "MomentumBalance",
    "StepProximity",
    "default_friction_mu",
]
