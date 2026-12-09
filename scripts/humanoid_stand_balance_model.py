"""Planar stand-balance model of the physical humanoid (Stage 3.1, lane S1).

Standard library only.  Two links on a flat, fixed pair of feet: the legs (both legs as one link,
ankle to hip) and the upper body (pelvis, torso, head and arms as one rigid link above the hips).
Masses and lengths come from PhysHumanoidBuilderV3; torques are limited to the preregistered joint
limits (two ankles 2 x 160, two hips 2 x 247.4 N m: the hip-norm cap with 80 N m of yaw reserve), and
the ankle torque is further limited by the feet: the ground can only supply it while the centre of
pressure stays on the soles (heel 0.095 m behind, toe 0.185 m ahead of the ankle), with a margin.

It compares the current stand law (HumanoidGaitV3.Stand: hips hold the thighs vertical, ankles hold
the shanks square to the feet, the DEC-61 stabiliser holds the trunk) with the proposed law
(docs/stage31/humanoid_stand_balance.md): ankles place the centre of pressure from the capture point,
hips hold the trunk upright, and a hip strategy when the centre of pressure saturates.  The proposed
law runs with the stabiliser off.

Run:  python3 scripts/humanoid_stand_balance_model.py
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

G = 9.81
# Legs (thighs + shins, both sides); the feet are on the ground.  Thigh COM at the hip (the builder's
# thigh collider is centred on the joint), shin COM 0.175 m below the knee, knee near straight.
M_LEG = 2 * (7.5 + 3.1)
L_LEG = 0.72  # ankle -> hip
C_LEG = (2 * 7.5 * L_LEG + 2 * 3.1 * 0.175) / M_LEG
I_LEG = 2 * 7.5 * (0.37**2 + 0.12**2) / 12 + 2 * 3.1 * (
    (0.35**2 + 0.095**2) / 12 + (0.175 - C_LEG) ** 2
)
I_LEG += 2 * 7.5 * (L_LEG - C_LEG) ** 2  # parallel axis of the thighs about the leg COM
# Upper body: pelvis 25, torso 19, head 4.5, arms 2 x 3.45 kg; COM 0.238 m above the hip axis.
M_UP = 25 + 19 + 4.5 + 2 * (1.8 + 1.2 + 0.45)
C_UP = 0.238
I_UP = 3.15
M_FEET = 2 * 0.9
M_TOTAL = M_LEG + M_UP + M_FEET
ANKLE_H = 0.075
TOE, HEEL = 0.185, 0.095
FOOT_CENTRE = (TOE - HEEL) / 2
ANKLE_LIMIT = 2 * 160.0
HIP_LIMIT = 2 * math.sqrt(260.0**2 - 80.0**2)
STAB_CLAMP = 80.0
TRUNK_FALL = math.radians(45.0)  # verifier fall: torso tilt above 45 deg


@dataclass
class Law:
    name: str
    proposed: bool
    stabiliser: bool
    cop_margin: float = 0.8  # fraction of the sole the centre of pressure may use
    k_capture: float = 1.5
    hip_kp: float = 600.0  # total over both hips, N m / rad of trunk pitch
    hip_kd: float = 90.0
    hip_strategy: bool = True
    hip_strategy_gain: float = 6.0  # rad of trunk lean per metre of capture-point excess
    hip_strategy_max: float = math.radians(25.0)


def com_x(t1: float, t2: float) -> float:
    return (
        M_LEG * C_LEG * math.sin(t1) + M_UP * (L_LEG * math.sin(t1) + C_UP * math.sin(t2))
    ) / M_TOTAL


def com_vx(t1: float, t2: float, w1: float, w2: float) -> float:
    return (
        M_LEG * C_LEG * math.cos(t1) * w1
        + M_UP * (L_LEG * math.cos(t1) * w1 + C_UP * math.cos(t2) * w2)
    ) / M_TOTAL


def com_h() -> float:
    """Whole-body COM height above the ankle axis, standing (the feet's own mass is at ankle height)."""
    return (M_LEG * C_LEG + M_UP * (L_LEG + C_UP)) / M_TOTAL


OMEGA = math.sqrt(G / com_h())


def torques(
    law: Law, state: tuple[float, float, float, float], hold: dict[str, float]
) -> tuple[float, float, float]:
    """(ankle torque on the legs, hip torque on the trunk, stabiliser torque on the trunk)."""
    t1, t2, w1, w2 = state
    stab = 0.0
    if not law.proposed:
        # HumanoidGaitV3.Stand: hip target -pitch holds the thigh's world angle at 0 (the reaction on the
        # pelvis is the trunk's); ankle target 0 holds the shank square to the flat foot.
        hip_on_leg = -500.0 * 2 * t1 - 40.0 * 2 * w1
        tau_h = max(-HIP_LIMIT, min(HIP_LIMIT, -hip_on_leg))
        tau_a = -420.0 * 2 * t1 - 36.0 * 2 * w1
    else:
        x = com_x(t1, t2)
        v = com_vx(t1, t2, w1, w2)
        xi = x + v / OMEGA
        lo, hi = -HEEL * law.cop_margin, TOE * law.cop_margin
        p_want = FOOT_CENTRE + (1 + law.k_capture) * (xi - FOOT_CENTRE)
        p = max(lo, min(hi, p_want))
        tau_a = -M_TOTAL * G * p  # the ground's moment for a centre of pressure at p
        trunk_ref = 0.0
        if law.hip_strategy:
            excess = p_want - p  # capture point beyond what the feet can supply
            hold["ref"] = max(
                -law.hip_strategy_max, min(law.hip_strategy_max, law.hip_strategy_gain * excess)
            )
            trunk_ref = hold["ref"]
        tau_h = -law.hip_kp * (t2 - trunk_ref) - law.hip_kd * w2
        tau_h = max(-HIP_LIMIT, min(HIP_LIMIT, tau_h))
    if law.stabiliser:
        stab = max(-STAB_CLAMP, min(STAB_CLAMP, -900.0 * t2 - 90.0 * w2))
    tau_a = max(-ANKLE_LIMIT, min(ANKLE_LIMIT, tau_a))
    return tau_a, tau_h, stab


def derivatives(
    law: Law, state: tuple[float, float, float, float], hold: dict[str, float]
) -> tuple[list[float], float]:
    t1, t2, w1, w2 = state
    tau_a, tau_h, stab = torques(law, state, hold)
    # The feet can only supply the ankle moment with the centre of pressure on the soles.
    fz = M_TOTAL * G  # quasi-static vertical load (a few per cent off in fast motions)
    lo, hi = -fz * TOE * law.cop_margin, fz * HEEL * law.cop_margin
    if law.proposed:
        tau_a = max(lo, min(hi, tau_a))
    else:
        # The current law does not watch the centre of pressure; a demand beyond the sole would lift a heel
        # or a toe.  Record it, and clamp to what the ground can give.
        if tau_a < -fz * TOE or tau_a > fz * HEEL:
            hold["foot_tip"] = 1.0
        tau_a = max(-fz * TOE, min(fz * HEEL, tau_a))
    hold["cop"] = -tau_a / fz
    m11 = I_LEG + M_LEG * C_LEG**2 + M_UP * L_LEG**2
    m12 = M_UP * L_LEG * C_UP * math.cos(t1 - t2)
    m22 = I_UP + M_UP * C_UP**2
    s12 = math.sin(t1 - t2)
    q1 = (
        tau_a
        - tau_h
        + (M_LEG * C_LEG + M_UP * L_LEG) * G * math.sin(t1)
        - M_UP * L_LEG * C_UP * s12 * w2 * w2
    )
    q2 = tau_h + stab + M_UP * C_UP * G * math.sin(t2) + M_UP * L_LEG * C_UP * s12 * w1 * w1
    det = m11 * m22 - m12 * m12
    a1 = (q1 * m22 - q2 * m12) / det
    a2 = (q2 * m11 - q1 * m12) / det
    hold["tau_a"], hold["tau_h"], hold["stab"] = tau_a, tau_h, stab
    return [w1, w2, a1, a2], tau_a


def simulate(
    law: Law, t1: float, t2: float, w1: float, w2: float, seconds: float = 6.0, dt: float = 0.001
) -> dict[str, float]:
    state = [t1, t2, w1, w2]
    hold: dict[str, float] = {"ref": 0.0}
    worst_trunk = abs(t2)
    peak_hip = peak_ankle = 0.0
    out = {"fell": 0.0, "foot_tip": 0.0, "t_fall": -1.0}
    steps = int(seconds / dt)
    for i in range(steps):
        k1, _ = derivatives(law, tuple(state), hold)
        mid = [s + 0.5 * dt * k for s, k in zip(state, k1, strict=True)]
        k2, _ = derivatives(law, tuple(mid), hold)
        mid = [s + 0.5 * dt * k for s, k in zip(state, k2, strict=True)]
        k3, _ = derivatives(law, tuple(mid), hold)
        end = [s + dt * k for s, k in zip(state, k3, strict=True)]
        k4, _ = derivatives(law, tuple(end), hold)
        state = [
            s + dt / 6 * (a + 2 * b + 2 * c + d)
            for s, a, b, c, d in zip(state, k1, k2, k3, k4, strict=True)
        ]
        derivatives(law, tuple(state), hold)
        worst_trunk = max(worst_trunk, abs(state[1]))
        peak_hip = max(peak_hip, abs(hold["tau_h"]))
        peak_ankle = max(peak_ankle, abs(hold["tau_a"]))
        if hold.get("foot_tip"):
            out["foot_tip"] = 1.0
        if abs(state[1]) > TRUNK_FALL or abs(state[0]) > math.radians(30):
            out["fell"], out["t_fall"] = 1.0, i * dt
            break
    out.update(
        worst_trunk_deg=math.degrees(worst_trunk),
        peak_hip=peak_hip,
        peak_ankle=peak_ankle,
        final_trunk_deg=math.degrees(state[1]),
        final_leg_deg=math.degrees(state[0]),
    )
    return out


def largest(
    law: Law, make: Callable[[float], tuple[float, float, float, float]], lo: float, hi: float
) -> float:
    """Largest value in [lo, hi] for which make(value) -> initial state is recovered (bisection)."""
    if simulate(law, *make(lo))["fell"]:
        return float("nan")
    if not simulate(law, *make(hi))["fell"]:
        return hi
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        if simulate(law, *make(mid))["fell"]:
            hi = mid
        else:
            lo = mid
    return lo


def report(state: tuple[float, float, float, float], laws: tuple[Law, ...]) -> None:
    for law in laws:
        r = simulate(law, *state)
        print(
            f"  {law.name}: fell {bool(r['fell'])} (t {r['t_fall']:.2f} s), worst trunk {r['worst_trunk_deg']:.1f} deg, "
            f"peak hip {r['peak_hip']:.0f}, peak ankle {r['peak_ankle']:.0f} N m"
        )


def main() -> None:
    print(
        f"model: legs {M_LEG:.1f} kg (COM {C_LEG:.3f} m above the ankle, I_c {I_LEG:.2f} kg m2), upper body "
        f"{M_UP:.1f} kg (COM {C_UP:.3f} m above the hip, I_c {I_UP:.2f}), total {M_TOTAL:.1f} kg; whole-body COM "
        f"{com_h():.3f} m above the ankle, omega {OMEGA:.2f} rad/s; hip limit (2 hips) {HIP_LIMIT:.0f} N m"
    )
    print(
        f"feet: centre of pressure toe {TOE} / heel {HEEL} m; the ground's largest ankle moment {M_TOTAL * G * TOE:.0f} "
        f"(toe) / {M_TOTAL * G * HEEL:.0f} (heel) N m in total, against 2 x 160 = 320 N m of joint limit"
    )
    current = Law("current Stand + stabiliser 80", proposed=False, stabiliser=True)
    ankle_only = Law(
        "proposed, ankle + trunk hold, no hip strategy, no stabiliser",
        True,
        False,
        hip_strategy=False,
    )
    proposed = Law("proposed, ankle + trunk hold + hip strategy, no stabiliser", True, False)
    proposed_stab = Law("proposed + stabiliser 80 (trim)", True, True)
    for legs, label in (
        (0.10, "legs +0.10 rad (idealised)"),
        (0.17, "legs +0.17 rad (measured chord, s33 12.0 s)"),
    ):
        s33 = (legs, math.radians(4.5), 0.16, 0.6)
        xi = com_x(*s33[:2]) + com_vx(*s33) / OMEGA
        print(
            f"\n(a) s33-like stand entry, {label}, trunk +4.5 deg at 0.6 rad/s, legs at 0.16 rad/s: COM "
            f"{com_x(*s33[:2]):.3f} m ahead of the ankle, capture point {xi:.3f} m (toe {TOE}, 80% margin {0.8 * TOE:.3f})"
        )
        report(s33, (current, ankle_only, proposed, proposed_stab))
    print("\n(b) recoverable ranges (largest value recovered, 6 s horizon):")

    cases = [
        (
            "trunk tilt at rest, legs vertical (deg)",
            lambda d: (0.0, math.radians(d), 0.0, 0.0),
            0.0,
            44.0,
        ),
        (
            "trunk tilt, falling at 0.6 rad/s, legs vertical (deg)",
            lambda d: (0.0, math.radians(d), 0.0, 0.6),
            0.0,
            44.0,
        ),
        (
            "whole-body lean at rest, legs and trunk together (deg)",
            lambda d: (math.radians(d), math.radians(d), 0.0, 0.0),
            0.0,
            25.0,
        ),
        (
            "push at upright, COM speed forward (m/s)",
            lambda v: (0.0, 0.0, v / (com_h()), v / (com_h())),
            0.0,
            1.5,
        ),
        (
            "push at upright, COM speed backward (m/s)",
            lambda v: (0.0, 0.0, -v / (com_h()), -v / (com_h())),
            0.0,
            1.5,
        ),
    ]
    for label, make, lo, hi in cases:
        row = []
        for law in (current, ankle_only, proposed):
            row.append(f"{largest(law, make, lo, hi):.3f}")
        print(f"  {label}: current {row[0]} | ankle only {row[1]} | ankle + hip strategy {row[2]}")
    print("\n(c) the proposed law at its limits (peaks):")
    for label, state in (
        ("trunk 30 deg at rest", (0.0, math.radians(30), 0.0, 0.0)),
        ("lean 8 deg at rest", (math.radians(8), math.radians(8), 0.0, 0.0)),
        ("push 0.4 m/s", (0.0, 0.0, 0.4 / com_h(), 0.4 / com_h())),
    ):
        r = simulate(proposed, *state)
        print(
            f"  {label}: fell {bool(r['fell'])}, worst trunk {r['worst_trunk_deg']:.1f} deg, peak hip {r['peak_hip']:.0f} "
            f"(limit {HIP_LIMIT:.0f}), peak ankle {r['peak_ankle']:.0f} (limit 320), final trunk "
            f"{r['final_trunk_deg']:.2f} deg, legs {r['final_leg_deg']:.2f} deg"
        )


if __name__ == "__main__":
    main()
