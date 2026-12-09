"""Is the executed lane change the plan's quintic?

Plan section 2, capability 9: "a quintic lane change".  The planner's lateral offset over a lane
change of duration T and width A is ``A * (10 s^3 - 15 s^4 + 6 s^5)`` with ``s = (t - t0) / T``.
The car's physics adds tracking error, so the executed path is compared with the best quintic
over its own window: the start t0, the duration T and the amplitude A are all fitted (the verifier
does not know the controller's choice), and the largest residual over that window must stay inside
the lock's ``lane_change_quintic_fit_tolerance_m``.  How far the car strayed before the window opens
is reported as ``prestart_drift_m`` and bounded on its own (the lock's ``lane_change_prestart_drift_max_m``).
Known limits (false rejects, never false accepts): detects quintics with T <= ~6.5 s and pre-start wander <= 5% of the amplitude.
A cubic ease, a linear ramp or a step fits worse by a wide margin.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# A lateral displacement below this is not a lane change (the car stayed in its lane).
LANE_CHANGE_MIN_DISPLACEMENT_M = 0.5
# The first sample that has left the lane by this much, or by this share of the whole excursion if that is
# more, starts the search for the quintic's t0.  A fixed 2 cm alone is tripped by the sideways wander of a car
# released at speed (8 cm in 2 s on d9-1 seed 11, 29 Oct), which pulled t0 away from the real manoeuvre.
DEPARTURE_M = 0.02
DEPARTURE_SHARE = 0.05
SEARCH_T0_BEFORE_DEPARTURE_S = 1.0
SEARCH_DURATION_S = (0.6, 8.0)


@dataclass(frozen=True)
class QuinticFit:
    residual_m: float
    start_s: float
    duration_s: float
    amplitude_m: float
    # Largest gap between the measured lateral acceleration and the fitted quintic's, as a share
    # of the quintic's peak acceleration (5.77 A / T^2).  A cubic, cosine or bang-bang ramp
    # sits within 3 cm of a quintic in POSITION but starts and ends at a different acceleration.
    acceleration_share: float = 0.0
    # How far the car had strayed from its starting lateral position before the fitted start t0: the
    # lane-keeping before the manoeuvre, reported on its own (it is not part of the quintic's shape).
    prestart_drift_m: float = 0.0


def quintic(s: float) -> float:
    s = min(max(s, 0.0), 1.0)
    return s * s * s * (10.0 - 15.0 * s + 6.0 * s * s)


# The fitted amplitude must account for the lateral travel: a window that sits on the quiet
# stretch of the path and "explains" none of the movement is not a lane change.
MIN_AMPLITUDE_SHARE = 0.9


def _fit(times: Sequence[float], values: Sequence[float], t0: float, duration: float, peak: float):
    """Least-squares amplitude on [t0, t0 + duration] and the largest residual in it."""
    stop = t0 + duration
    window = [(t, v) for t, v in zip(times, values, strict=True) if t0 <= t <= stop]
    if len(window) < 8:
        return None
    basis = [quintic((t - t0) / duration) for t, _ in window]
    denominator = sum(b * b for b in basis)
    if denominator <= 1e-12:
        return None
    amplitude = sum(b * v for b, (_, v) in zip(basis, window, strict=True)) / denominator
    if abs(amplitude) < MIN_AMPLITUDE_SHARE * peak:
        return None
    residual = max(abs(amplitude * b - v) for b, (_, v) in zip(basis, window, strict=True))
    return residual, amplitude


def fit_quintic_lane_change(
    times: Sequence[float],
    lateral: Sequence[float],
) -> QuinticFit | None:
    """The best quintic (t0, T, A) for the lateral path, or None if the car never left its lane.

    ``lateral`` is the signed route-lateral position; its first sample is the lane the car started
    in.  The search is coarse (0.05 s) then refined (0.01 s); the result is deterministic.
    """
    if len(times) != len(lateral) or len(times) < 10:
        return None
    base = lateral[0]
    shifted = [value - base for value in lateral]
    peak = max(abs(v) for v in shifted)
    if peak < LANE_CHANGE_MIN_DISPLACEMENT_M:
        return None
    threshold = max(DEPARTURE_M, DEPARTURE_SHARE * peak)
    departure = next(
        (index for index, value in enumerate(shifted) if abs(value) >= threshold), None
    )
    if departure is None:
        return None
    t_dep = times[departure]
    best: tuple[float, float, float, float] | None = None

    def consider(t0: float, duration: float) -> None:
        nonlocal best
        fitted = _fit(times, shifted, t0, duration, peak)
        if fitted is None:
            return
        residual, amplitude = fitted
        if best is None or residual < best[0]:
            best = (residual, t0, duration, amplitude)

    low_t0 = t_dep - SEARCH_T0_BEFORE_DEPARTURE_S
    step = 0.05
    count_t0 = int((SEARCH_T0_BEFORE_DEPARTURE_S + 0.1) / step) + 1
    count_t = int((SEARCH_DURATION_S[1] - SEARCH_DURATION_S[0]) / step) + 1
    for i in range(count_t0):
        for j in range(count_t):
            consider(low_t0 + i * step, SEARCH_DURATION_S[0] + j * step)
    if best is None:
        return None
    _, coarse_t0, coarse_t, _ = best
    for i in range(-5, 6):
        for j in range(-5, 6):
            duration = coarse_t + j * 0.01
            if duration > 0.2:
                consider(coarse_t0 + i * 0.01, duration)
    residual, t0, duration, amplitude = best
    return QuinticFit(
        residual,
        t0,
        duration,
        amplitude,
        _acceleration_share(times, shifted, t0, duration, amplitude),
        max([abs(v) for t, v in zip(times, shifted, strict=True) if t < t0], default=0.0),
    )


def quintic_acceleration(s: float) -> float:
    """Second derivative of the quintic with respect to s."""
    s = min(max(s, 0.0), 1.0)
    return 60.0 * s - 180.0 * s * s + 120.0 * s**3


def _acceleration_share(
    times: Sequence[float], values: Sequence[float], t0: float, duration: float, amplitude: float
) -> float:
    peak = 5.7735 * abs(amplitude) / (duration * duration)
    if peak <= 1e-9:
        return float("inf")
    worst = 0.0
    for index in range(1, len(times) - 1):
        if not t0 <= times[index] <= t0 + duration:
            continue
        step = (times[index + 1] - times[index - 1]) / 2.0
        if step <= 0.0:
            continue
        measured = (values[index + 1] - 2.0 * values[index] + values[index - 1]) / (step * step)
        planned = amplitude * quintic_acceleration((times[index] - t0) / duration) / duration**2
        worst = max(worst, abs(measured - planned))
    return worst / peak


__all__ = [
    "LANE_CHANGE_MIN_DISPLACEMENT_M",
    "QuinticFit",
    "fit_quintic_lane_change",
    "quintic",
    "quintic_acceleration",
]
