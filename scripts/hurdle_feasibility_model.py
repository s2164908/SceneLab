"""First-principles feasibility model for the capability-3 hurdle (Stage 3.1, lane S1).

Standard library only.  Every body number is read from ``PhysHumanoidBuilderV3`` /
``ConfigureJointLimits`` (UnityProjectV3/Assets/SceneLabV3/Runtime/Humanoid/PhysHumanoidV3.cs) and
the preregistered joint torque limits (docs/stage31/humanoid_limits.md); see
docs/stage31/hurdle_feasibility_senior.md for the assumptions.

The question answered here: what is the shortest swing (lift-off to touchdown of one foot) in which
the swing leg of this body can carry its foot over a 0.25 m x 0.30 m hurdle with the sole at least
0.30 m above the ground (0.05 m margin) while the hip moves forward at ``v``, with hip <= 260 N m and
knee <= 240 N m?  The swing leg is a planar two-link chain (thigh; shank + foot) hanging from a hip
that moves at a constant height and constant forward speed (so no inertial load from the pelvis).
The foot leaves the ground at rest and lands at rest (its velocity relative to the hip is -v at both
ends).  The ankle is a position-controlled joint with a +-35 deg range: the foot is held level when
the shank is within 35 deg of vertical, and pitched by the excess otherwise.

Run:  python3 scripts/hurdle_feasibility_model.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass

G = 9.81

# ---- body, from PhysHumanoidBuilderV3 -------------------------------------------------------------
MASS = {  # kg
    "pelvis": 25.0,
    "torso": 19.0,
    "head": 4.5,
    "upper_arm": 1.8,
    "forearm": 1.2,
    "hand": 0.45,
    "thigh": 7.5,
    "shin": 3.1,
    "foot": 0.9,
}
TOTAL_MASS = (
    MASS["pelvis"]
    + MASS["torso"]
    + MASS["head"]
    + 2 * (MASS["upper_arm"] + MASS["forearm"] + MASS["hand"])
    + 2 * (MASS["thigh"] + MASS["shin"] + MASS["foot"])
)
L_THIGH = 0.37  # hip -> knee (shin link offset)
L_SHIN = 0.35  # knee -> ankle (foot link offset)
ANKLE_TO_SOLE = 0.075
TOE_AHEAD = 0.185  # foot box: centre 0.045 ahead of the ankle, 0.28 long
HEEL_BACK = 0.095
SHIN_HALF = 0.0475  # shin box 0.095 deep
HIP_BELOW_PELVIS = 0.08
ANKLE_RANGE = math.radians(35.0)
HIP_FLEX_MAX = math.radians(100.0)
HIP_EXT_MAX = math.radians(35.0)
KNEE_MAX = math.radians(140.0)
STABILISER_CLAMP = 80.0
HIP_LIMIT = 260.0
KNEE_LIMIT = 240.0
ANKLE_LIMIT = 160.0

# Thigh: a SphericalJoint link whose BoxCollider is centred on the joint (the builder offsets only
# revolute limbs), so Unity's automatic centre of mass puts the thigh mass at the hip.
THIGH_COM = 0.0
THIGH_I = MASS["thigh"] * (0.37**2 + 0.12**2) / 12.0
# Shank + foot as one link: shin COM 0.175 below the knee, foot lumped at the ankle.
SHANK_FOOT_M = MASS["shin"] + MASS["foot"]
SHANK_FOOT_COM = (MASS["shin"] * 0.175 + MASS["foot"] * L_SHIN) / SHANK_FOOT_M
SHANK_FOOT_I = (
    MASS["shin"] * (0.35**2 + 0.095**2) / 12.0
    + MASS["shin"] * (SHANK_FOOT_COM - 0.175) ** 2
    + MASS["foot"] * (0.075**2 + 0.28**2) / 12.0
    + MASS["foot"] * (L_SHIN - SHANK_FOOT_COM) ** 2
)

# ---- task -------------------------------------------------------------------------------------------
HURDLE_H = 0.25
HURDLE_D = 0.30
SOLE_NEEDED = HURDLE_H + 0.05


@dataclass(frozen=True)
class Shape:
    f0: float  # ankle behind the hip at lift-off, as a fraction of the leg's reach at that height
    f1: float  # ankle ahead of the hip at touchdown, same
    p: int  # ground-frame foot speed profile s^p (1 - s)^q: zero at lift-off and touchdown
    q: int
    rise: float  # ankle rise above its standing height (m)
    a: float  # fraction of the swing spent rising
    b: float  # fraction spent descending


@dataclass(frozen=True)
class Result:
    ok: bool
    hip_peak: float
    knee_peak: float
    hip_power_peak: float
    knee_power_peak: float
    hip_speed_peak: float
    reason: str
    clear: bool = False
    hip_torques: tuple[float, ...] = ()


def _beta_cdf(p: int, q: int, samples: int) -> list[float]:
    """Normalised running integral of s^p (1 - s)^q on samples + 1 points (trapezoid)."""
    density = [(i / samples) ** p * (1 - i / samples) ** q for i in range(samples + 1)]
    cdf = [0.0]
    for i in range(1, samples + 1):
        cdf.append(cdf[-1] + 0.5 * (density[i] + density[i - 1]))
    return [c / cdf[-1] for c in cdf]


def _min_jerk(s: float) -> float:
    s = min(1.0, max(0.0, s))
    return 10 * s**3 - 15 * s**4 + 6 * s**5


def _bump(s: float, a: float, b: float) -> float:
    if s < a:
        return _min_jerk(s / a)
    if s > 1 - b:
        return _min_jerk((1 - s) / b)
    return 1.0


def _ik(x: float, y: float) -> tuple[float, float] | None:
    """Absolute thigh and shank angles from the downward vertical (forward positive), knee forward."""
    d = math.hypot(x, y)
    if d > L_THIGH + L_SHIN - 1e-3 or d < abs(L_THIGH - L_SHIN) + 1e-3:
        return None
    cos_beta = (L_THIGH**2 + d * d - L_SHIN**2) / (2 * L_THIGH * d)
    phi1 = math.atan2(x, -y) + math.acos(max(-1.0, min(1.0, cos_beta)))
    cos_knee = (L_THIGH**2 + L_SHIN**2 - d * d) / (2 * L_THIGH * L_SHIN)
    knee = math.pi - math.acos(max(-1.0, min(1.0, cos_knee)))
    return phi1, phi1 - knee


def _foot_lowest(ankle_x: float, ankle_y: float, phi2: float) -> tuple[float, float, float]:
    """(lowest y, min x, max x) of the foot box; level when the ankle range allows it."""
    if phi2 < -ANKLE_RANGE:
        pitch = phi2 + ANKLE_RANGE  # toe down
    elif phi2 > ANKLE_RANGE:
        pitch = phi2 - ANKLE_RANGE  # toe up
    else:
        pitch = 0.0
    ys, xs = [], []
    for dx in (-HEEL_BACK, TOE_AHEAD):
        for dy in (0.0, -ANKLE_TO_SOLE):
            xs.append(ankle_x + dx * math.cos(pitch) - dy * math.sin(pitch))
            ys.append(ankle_y + dx * math.sin(pitch) + dy * math.cos(pitch))
    return min(ys), min(xs), max(xs)


def swing(duration: float, shape: Shape, speed: float, hip_h: float, samples: int = 240) -> Result:
    dt = duration / samples
    ts = [i * dt for i in range(samples + 1)]
    phis: list[tuple[float, float]] = []
    forbidden: list[tuple[float, float]] = []
    toe_start = heel_end = 0.0
    reach = math.sqrt(max(0.0, (L_THIGH + L_SHIN - 2e-3) ** 2 - (hip_h - ANKLE_TO_SOLE) ** 2))
    x0, x1 = -shape.f0 * reach, shape.f1 * reach
    stride = speed * duration + x1 - x0
    cdf = _beta_cdf(shape.p, shape.q, samples)
    for i, t in enumerate(ts):
        s = t / duration
        x = x0 + stride * cdf[i] - speed * t
        ankle_y = ANKLE_TO_SOLE + shape.rise * _bump(s, shape.a, shape.b)
        solved = _ik(x, ankle_y - hip_h)
        if solved is None:
            return Result(False, 0, 0, 0, 0, 0, "reach")
        phi1, phi2 = solved
        if phi1 > HIP_FLEX_MAX or phi1 < -HIP_EXT_MAX or phi1 - phi2 > KNEE_MAX:
            return Result(False, 0, 0, 0, 0, 0, "joint range")
        phis.append(solved)
        ground_x = speed * t + x
        low, lo_x, hi_x = _foot_lowest(ground_x, ankle_y, phi2)
        if i == 0:
            toe_start = hi_x
        if i == samples:
            heel_end = lo_x
        # Hurdle front edge positions xf for which this sample touches: the foot box overlaps
        # [xf, xf + depth] with its lowest point below the required sole height.
        if low < SOLE_NEEDED:
            forbidden.append((lo_x - HURDLE_D, hi_x))
        # Shin: points from the knee to the ankle must stay above the hurdle top + margin.
        knee_x = ground_x - L_SHIN * math.sin(phi2)
        knee_y = ankle_y + L_SHIN * math.cos(phi2)
        for k in range(1, 6):
            px = knee_x + (ground_x - knee_x) * k / 5
            py = knee_y + (ankle_y - knee_y) * k / 5 - SHIN_HALF
            if py < SOLE_NEEDED:
                forbidden.append((px - HURDLE_D, px))
    clear = _free_front_edge(forbidden, toe_start, heel_end - HURDLE_D)
    hip_peak = knee_peak = hip_power = knee_power = hip_speed = 0.0
    hip_torques = [0.0]
    m1, c1, i1 = MASS["thigh"], THIGH_COM, THIGH_I
    m2, c2, i2 = SHANK_FOOT_M, SHANK_FOOT_COM, SHANK_FOOT_I
    for i in range(1, samples):
        (p1, p2), (a1, a2), (b1, b2) = phis[i], phis[i - 1], phis[i + 1]
        w1, w2 = (b1 - a1) / (2 * dt), (b2 - a2) / (2 * dt)
        e1, e2 = (b1 - 2 * p1 + a1) / dt**2, (b2 - 2 * p2 + a2) / dt**2
        cos12, sin12 = math.cos(p1 - p2), math.sin(p1 - p2)
        q1 = (
            (i1 + m1 * c1 * c1 + m2 * L_THIGH**2) * e1
            + m2 * L_THIGH * c2 * cos12 * e2
            + m2 * L_THIGH * c2 * sin12 * w2 * w2
            + (m1 * c1 + m2 * L_THIGH) * G * math.sin(p1)
        )
        q2 = (
            m2 * L_THIGH * c2 * cos12 * e1
            + (i2 + m2 * c2 * c2) * e2
            - m2 * L_THIGH * c2 * sin12 * w1 * w1
            + m2 * c2 * G * math.sin(p2)
        )
        tau_knee, tau_hip = q2, q1 + q2
        hip_torques.append(tau_hip)
        hip_peak = max(hip_peak, abs(tau_hip))
        knee_peak = max(knee_peak, abs(tau_knee))
        hip_power = max(hip_power, abs(tau_hip * w1))
        knee_power = max(knee_power, abs(tau_knee * (w1 - w2)))
        hip_speed = max(hip_speed, abs(w1))
    within = hip_peak <= HIP_LIMIT and knee_peak <= KNEE_LIMIT
    reason = "" if within and clear else ("clearance" if not clear else "torque")
    hip_torques.append(hip_torques[-1])
    return Result(
        within and clear,
        hip_peak,
        knee_peak,
        hip_power,
        knee_power,
        hip_speed,
        reason,
        clear,
        tuple(hip_torques),
    )


def _free_front_edge(forbidden: list[tuple[float, float]], lo: float, hi: float) -> bool:
    """Is there a front-edge position in [lo, hi] outside every forbidden interval?"""
    if hi < lo:
        return False
    point = lo
    for start, end in sorted(forbidden):
        if start > point:
            break
        point = max(point, end + 1e-4)
        if point > hi:
            return False
    return point <= hi


def shapes() -> list[Shape]:
    out = []
    for f0 in (0.5, 0.75, 0.95):
        for f1 in (0.5, 0.75, 0.95):
            for p in (1, 2, 3):
                for q in (1, 2, 3):
                    for rise in (0.30, 0.34, 0.38, 0.42, 0.46):
                        for a in (0.2, 0.3, 0.4, 0.5):
                            for b in (0.2, 0.3, 0.4):
                                if a + b <= 0.9:
                                    out.append(Shape(f0, f1, p, q, rise, a, b))
    return out


def min_swing(speed: float, hip_h: float) -> tuple[float, Shape | None, Result | None]:
    best_t, best_shape, best_res = math.inf, None, None
    for shape in shapes():
        hi = min(best_t, 0.9)
        if not swing(hi, shape, speed, hip_h).ok:
            continue
        lo = 0.05
        for _ in range(10):
            mid = 0.5 * (lo + hi)
            if swing(mid, shape, speed, hip_h).ok:
                hi = mid
            else:
                lo = mid
        if hi < best_t:
            best_t, best_shape, best_res = hi, shape, swing(hi, shape, speed, hip_h)
    return best_t, best_shape, best_res


def upper_body_pitch_inertia() -> tuple[float, float]:
    """(mass, pitch inertia about its own COM) of pelvis + torso + head + both arms, arms hanging."""
    # (mass, height above the pelvis origin, own pitch inertia about the link COM)
    parts = [
        (MASS["pelvis"], 0.0, 0.4 * MASS["pelvis"] * 0.17**2),  # capsule h = 2r: a sphere
        (MASS["torso"], 0.22, MASS["torso"] * (0.62**2 + 0.20**2) / 12),
        (MASS["head"], 0.62, MASS["head"] * (0.22**2 + 0.18**2) / 12),
        (2 * MASS["upper_arm"], 0.48, 2 * MASS["upper_arm"] * (0.30**2 + 0.075**2) / 12),
        (2 * MASS["forearm"], 0.05, 2 * MASS["forearm"] * (0.26**2 + 0.065**2) / 12),
        (2 * MASS["hand"], -0.08, 2 * MASS["hand"] * (0.12**2 + 0.09**2) / 12),
    ]
    mass = sum(m for m, _, _ in parts)
    com = sum(m * h for m, h, _ in parts) / mass
    inertia = sum(i + m * (h - com) ** 2 for m, h, i in parts)
    return mass, inertia


def body_summary() -> None:
    pelvis_h = HIP_BELOW_PELVIS + L_THIGH + L_SHIN + ANKLE_TO_SOLE
    # Heights above the ground of each link's centre of mass, standing (pelvis origin at pelvis_h).
    parts = [
        (MASS["pelvis"], pelvis_h),
        (MASS["torso"], pelvis_h + 0.22),
        (MASS["head"], pelvis_h + 0.62),
        (2 * MASS["upper_arm"], pelvis_h + 0.48),
        (2 * MASS["forearm"], pelvis_h + 0.18 - 0.13),
        (2 * MASS["hand"], pelvis_h - 0.08),
        (2 * MASS["thigh"], pelvis_h - HIP_BELOW_PELVIS - THIGH_COM),
        (2 * MASS["shin"], pelvis_h - HIP_BELOW_PELVIS - L_THIGH - 0.175),
        (2 * MASS["foot"], ANKLE_TO_SOLE - 0.0375),
    ]
    com = sum(m * h for m, h in parts) / TOTAL_MASS
    trunk = MASS["pelvis"] + MASS["torso"] + MASS["head"]
    print(
        f"total mass {TOTAL_MASS:.1f} kg; rigid trunk (pelvis+torso+head) {trunk:.1f} kg "
        f"({100 * trunk / TOTAL_MASS:.0f}%); one leg {MASS['thigh'] + MASS['shin'] + MASS['foot']:.1f} kg"
    )
    print(
        f"standing pelvis origin {pelvis_h:.3f} m, hip {pelvis_h - HIP_BELOW_PELVIS:.3f} m, "
        f"whole-body COM {com:.3f} m; leg hip->ankle {L_THIGH + L_SHIN:.2f} m, hip->sole "
        f"{L_THIGH + L_SHIN + ANKLE_TO_SOLE:.3f} m"
    )
    print(
        f"swing link 2 (shank+foot): m {SHANK_FOOT_M:.1f} kg, COM {SHANK_FOOT_COM:.3f} m below knee, "
        f"I_c {SHANK_FOOT_I:.4f} kg m2; thigh I_c {THIGH_I:.4f} kg m2 (COM at the hip)"
    )
    straight = THIGH_I + SHANK_FOOT_I + SHANK_FOOT_M * (L_THIGH + SHANK_FOOT_COM) ** 2
    print(f"leg inertia about the hip, straight: {straight:.3f} kg m2")
    upper_m, upper_i = upper_body_pitch_inertia()
    print(
        f"upper body (trunk + arms) {upper_m:.1f} kg, pitch inertia about its COM {upper_i:.2f} kg m2"
    )


def kinematics_summary() -> None:
    print("\nankle height needed for a sole 0.30 m above the ground, by foot pitch (toe down):")
    for deg in (0, 10, 20, 30, 45):
        low, _, _ = _foot_lowest(0.0, 0.0, -ANKLE_RANGE - math.radians(deg))
        print(f"  {deg:2d} deg -> ankle >= {SOLE_NEEDED - low:.3f} m")


def stance_budget(
    speed: float, hip_h: float, swing_t: float, hip_torques: tuple[float, ...] = ()
) -> None:
    leg = L_THIGH + L_SHIN
    sweep = 2 * math.sqrt(max(0.0, leg**2 - (hip_h - ANKLE_TO_SOLE) ** 2))
    stance = sweep / speed
    flight = max(0.0, (swing_t - stance) / 2)
    vz = G * flight / 2
    mean_f = TOTAL_MASS * G * (stance + flight) / stance
    peak_f = mean_f * math.pi / 2
    print(
        f"  v {speed:.1f} m/s, hip {hip_h:.2f} m: stance sweep <= {sweep:.2f} m -> stance <= "
        f"{stance:.3f} s; swing {swing_t:.3f} s needs flight >= {flight:.3f} s per step "
        f"(take-off v_z {vz:.2f} m/s, COM rise {G * flight**2 / 8 * 100:.1f} cm); stance GRF mean "
        f"{mean_f / (TOTAL_MASS * G):.2f} bw, peak (half-sine) {peak_f / (TOTAL_MASS * G):.2f} bw "
        f"= {peak_f:.0f} N"
    )
    if hip_torques and flight > 0:
        n = len(hip_torques) - 1
        dt = swing_t / n
        k = max(1, round(flight / dt))
        first = sum(hip_torques[: k + 1]) * dt
        last = sum(hip_torques[n - k :]) * dt
        _, upper_i = upper_body_pitch_inertia()
        budget = STABILISER_CLAMP * flight
        print(
            f"    swing-hip angular impulse on the trunk in the first / last flight: {first:+.1f} / "
            f"{last:+.1f} N m s against {budget:.1f} N m s from an {STABILISER_CLAMP:.0f} N m "
            f"stabiliser; uncancelled, the excess turns the upper body ({upper_i:.2f} kg m2) by up "
            f"to {max(abs(first), abs(last)) / upper_i:.1f} rad/s"
        )
    for knee_deg in (20, 30, 40):
        d = math.sqrt(
            L_THIGH**2 + L_SHIN**2 - 2 * L_THIGH * L_SHIN * math.cos(math.radians(180 - knee_deg))
        )
        lever = L_THIGH * L_SHIN * math.sin(math.radians(180 - knee_deg)) / d
        print(
            f"    stance knee {knee_deg} deg: knee lever {lever:.3f} m -> knee moment at peak "
            f"{peak_f * lever:.0f} N m (limit {KNEE_LIMIT:.0f}); CoP within "
            f"{ANKLE_LIMIT / peak_f:.3f} m of the ankle (ankle limit {ANKLE_LIMIT:.0f})"
        )


def main() -> None:
    body_summary()
    kinematics_summary()
    print("\nminimum hurdle-crossing swing (one foot), hip at constant height and speed:")
    rows = []
    for speed in (3.0, 3.4):
        for hip_h in (0.70, 0.73, 0.76):
            t, shape, res = min_swing(speed, hip_h)
            rows.append((speed, hip_h, t, res.hip_torques if res else ()))
            if shape is None or res is None:
                print(f"  v {speed} hip {hip_h}: no feasible swing up to 0.9 s")
                continue
            print(
                f"  v {speed:.1f} m/s, hip {hip_h:.2f} m: T_min {t:.3f} s with {shape}; peaks hip "
                f"{res.hip_peak:.0f} N m, knee {res.knee_peak:.0f} N m, hip power "
                f"{res.hip_power_peak:.0f} W, knee power {res.knee_power_peak:.0f} W, hip speed "
                f"{res.hip_speed_peak:.1f} rad/s"
            )
    print("\nlane B's gait swing (0.14 s): least peak torques among shapes that clear the hurdle:")
    for speed, hip_h, _, _ in rows:
        clearing = [r for r in (swing(0.14, s, speed, hip_h) for s in shapes()) if r.clear]
        if not clearing:
            print(f"  v {speed:.1f}, hip {hip_h:.2f}: no shape clears the hurdle in 0.14 s")
            continue
        best = min(clearing, key=lambda r: max(r.hip_peak / HIP_LIMIT, r.knee_peak / KNEE_LIMIT))
        print(
            f"  v {speed:.1f}, hip {hip_h:.2f}: hip {best.hip_peak:.0f} N m, knee "
            f"{best.knee_peak:.0f} N m ({max(best.hip_peak / HIP_LIMIT, best.knee_peak / KNEE_LIMIT):.1f}x "
            f"the limit)"
        )
    print("\nstance and flight budget for that swing:")
    for speed, hip_h, t, torques in rows:
        if math.isfinite(t):
            stance_budget(speed, hip_h, t, torques)


if __name__ == "__main__":
    main()
