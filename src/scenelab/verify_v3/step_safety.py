"""Per-step stopping clearance recomputed from each actor type's own frozen envelope.

A controller that stops a body next to a hazard writes one decision per step (gap to the hazard,
speed, the latency and deceleration it used).  The verifier does not take its word: for every
step it recomputes ``margin = gap - policy - (v * t_lat + v^2 / (2 * a_cal))`` with the envelope
frozen for *that actor type* (car, humanoid, Jackal), checks that the controller used that same
envelope, and that the body never crossed the policy line.  An actor type without an envelope fails
closed; the shared default (a_cal 5 m/s^2, t_lat 0.1 s) is acceptable only for an entry marked
``pending`` and only while ``ALLOW_PENDING_ENVELOPES`` holds (until RC0).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from scenelab.stage31.lock import THRESHOLDS

ALLOW_PENDING_ENVELOPES: Final = bool(THRESHOLDS["strictness"]["ALLOW_PENDING_ENVELOPES"])
# Both numbers are exported as float32 by the controller; the verifier's are decimal JSON.
ENVELOPE_RELATIVE_TOLERANCE: Final = 1e-4
SHARED_DEFAULT_A_CAL: Final = 5.0
SHARED_DEFAULT_T_LAT: Final = 0.1
HAZARDS: Final = frozenset({"cliff", "shoreline", "water"})


@dataclass(frozen=True)
class ActorEnvelope:
    t_lat_s: float
    a_cal_m_s2: float
    pending: bool = False
    # The validity domain of a measured envelope (``scripts/stage31_envelope.py``): a run beyond
    # it is outside what was calibrated and fails closed.
    speed_max_m_s: float | None = None
    stabiliser_clamp_nm: float | None = None


@dataclass(frozen=True)
class StepSafety:
    predicates: dict[str, bool]
    metrics: dict[str, float]


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(float(value)) else None


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= ENVELOPE_RELATIVE_TOLERANCE * max(abs(a), abs(b), 1e-9)


# The domain's speed is the trigger speed of a stop; the gait ripples around it, so the peak is
# taken of the speed averaged over half a second (25 frames).
DOMAIN_SPEED_WINDOW_FRAMES: Final = 25
DOMAIN_SPEED_TOLERANCE_M_S: Final = 0.05


def _peak_smoothed_speed(frames: Mapping[float, tuple[float, float]]) -> float | None:
    speeds = [frames[t][1] for t in sorted(frames) if t > 0.0]
    if not speeds:
        return None
    window = min(DOMAIN_SPEED_WINDOW_FRAMES, len(speeds))
    running = sum(speeds[:window])
    best = running
    for index in range(window, len(speeds)):
        running += speeds[index] - speeds[index - window]
        best = max(best, running)
    return best / window


def step_safety(
    events: Sequence[Mapping[str, Any]],
    *,
    actor_type: str | None,
    envelopes: Mapping[str, ActorEnvelope] | None,
    frames: Mapping[float, tuple[float, float]] | None = None,
    policy_m: float | None = None,
    stabiliser_bound_nm: float | None = None,
) -> StepSafety | None:
    """``None`` while the factory supplied no envelopes at all (the predicate is then absent).

    With ``frames`` (the gap and planar speed recomputed from telemetry and the built geometry for
    every frame) and ``policy_m`` (the scene's stop distance) the clearance predicates are decided
    from those recomputed values, never from the controller's own row values: a controller that
    over-reports its gap gains no margin.  The rows then only have to agree with the bytes
    (``step_rows_match_telemetry``) and with the frozen envelope and policy.
    """
    if envelopes is None:
        return None
    entry = envelopes.get(actor_type) if actor_type is not None else None
    available = entry is not None and (not entry.pending or ALLOW_PENDING_ENVELOPES)
    metrics: dict[str, float] = {"step_envelope_available": float(available)}
    if entry is None or not available:
        return StepSafety({"step_envelope_available": False}, metrics)
    metrics["step_envelope_pending"] = float(entry.pending)
    metrics["step_envelope_a_cal_m_s2"] = entry.a_cal_m_s2
    metrics["step_envelope_t_lat_s"] = entry.t_lat_s

    steps = [
        event
        for event in events
        if event.get("type") == "safety_decision"
        and event.get("hazard") in HAZARDS
        and event.get("forced_entry_control") is not True
        and (_number(event.get("t")) or 0.0) > 0.0
    ]
    uses_envelope = True
    worst_margin: float | None = None
    worst_gap: float | None = None
    margin: float | None
    beyond: float | None
    for event in steps:
        gap = _number(event.get("gap_m"))
        policy = _number(event.get("policy_m"))
        speed = _number(event.get("speed_m_s"))
        latency = _number(event.get("latency_s"))
        decel = _number(event.get("calibrated_decel_m_s2"))
        if None in (gap, policy, speed, latency, decel) or speed < 0:  # type: ignore[operator]
            uses_envelope = False
            continue
        assert gap is not None and policy is not None and speed is not None
        assert latency is not None and decel is not None
        if not _close(latency, entry.t_lat_s) or not _close(decel, entry.a_cal_m_s2):
            uses_envelope = False
        margin = gap - policy - (speed * entry.t_lat_s + speed**2 / (2 * entry.a_cal_m_s2))
        worst_margin = margin if worst_margin is None else min(worst_margin, margin)
        worst_gap = gap - policy if worst_gap is None else min(worst_gap, gap - policy)
    metrics["step_decisions"] = float(len(steps))
    if worst_margin is not None:
        metrics["step_min_margin_reported_m"] = worst_margin
    margin, beyond = worst_margin, worst_gap
    policy_agrees = True
    if frames is not None and policy_m is not None:
        margin = None
        beyond = None
        for frame_t, (gap, speed) in frames.items():
            if frame_t <= 0.0:
                continue
            d_stop = speed * entry.t_lat_s + speed**2 / (2 * entry.a_cal_m_s2)
            frame_margin = gap - policy_m - d_stop
            margin = frame_margin if margin is None else min(margin, frame_margin)
            beyond = gap - policy_m if beyond is None else min(beyond, gap - policy_m)
        policy_agrees = all(
            _number(event.get("policy_m")) is not None
            and abs(float(event["policy_m"]) - policy_m) <= 1e-6
            for event in steps
        )
    domain_ok = True
    if entry.speed_max_m_s is not None:
        peak = _peak_smoothed_speed(frames) if frames else None
        if peak is None:
            speeds = [v for event in steps if (v := _number(event.get("speed_m_s"))) is not None]
            peak = max(speeds) if speeds else None
        domain_ok = peak is not None and peak <= entry.speed_max_m_s + DOMAIN_SPEED_TOLERANCE_M_S
        if peak is not None:
            metrics["step_peak_speed_m_s"] = peak
            metrics["step_calibrated_speed_max_m_s"] = entry.speed_max_m_s
    if entry.stabiliser_clamp_nm is not None:
        domain_ok = domain_ok and (
            stabiliser_bound_nm is not None
            and stabiliser_bound_nm <= entry.stabiliser_clamp_nm + 1e-6
        )
    predicates = {
        "step_envelope_available": True,
        "inside_calibrated_domain": domain_ok,
        "step_decisions_present": bool(steps),
        "controller_uses_frozen_envelope": uses_envelope and bool(steps),
        "step_policy_matches_scene": policy_agrees,
        "step_clearance_nonnegative": margin is not None and margin >= 0.0,
        "policy_line_never_crossed": beyond is not None and beyond >= 0.0,
    }
    if margin is not None:
        metrics["step_min_margin_m"] = margin
    if beyond is not None:
        metrics["step_min_clearance_beyond_policy_m"] = beyond
    return StepSafety(predicates, metrics)


# A decision row is written every 5 ms and a telemetry row every 20 ms: the rows of a frame are
# averaged before they are compared.  Measured on stage31-hum-cap5-r8 and -cap6-r3 with their
# clocks aligned and the as-built toe offset (0.185 m): the frame-mean gap differs by at most
# 0.10 m (gait sway of the leading foot).
GAP_TOLERANCE_M: Final = 0.15
# The speed is compared like with like.  The safety controller reads the body's velocity before the
# body's own step, so a row stamped ``t`` holds the speed of ``t - ROW_STATE_LAG_S`` (the row of
# step k equals the audit's speed of step k - 1; one step fits the honest bundles better than 0, 2.5,
# 7.5 or 10 ms).  The telemetry speed is interpolated linearly to those state times and the mean
# of a frame's rows is compared with the mean of the interpolated speeds.  The unaligned frame mean
# was 0.418-0.423 m/s off through the heel strike of a flat shoreline stop (a 31 N s impulse in
# 5 ms, S1's cap 6 v8 runs s52/s58/s61), and no speed filter is involved: the row is the raw
# articulation velocity.  Tolerance: 1.25 x the largest aligned error over the 142 honest bundles
# held on 30 Oct (0.099 m/s), 0.125 m/s; it was 0.40 for the unaligned mean, whose honest maximum
# was 0.392 before those runs.
SPEED_TOLERANCE_M_S: Final = 0.125
TELEMETRY_FRAME_S: Final = 0.02
ROW_STATE_LAG_S: Final = 0.005


def _speed_at(
    times: Sequence[float], frames: Mapping[float, tuple[float, float]], t: float
) -> float:
    """The telemetry speed at ``t``: linear between the two frames around it, the end frame beyond."""
    import bisect

    index = bisect.bisect_left(times, t)
    if index <= 0:
        return frames[times[0]][1]
    if index >= len(times):
        return frames[times[-1]][1]
    before, after = times[index - 1], times[index]
    weight = (t - before) / (after - before)
    return frames[before][1] + weight * (frames[after][1] - frames[before][1])


def step_rows_match_telemetry(
    events: Sequence[Mapping[str, Any]],
    frames: Mapping[float, tuple[float, float]],
) -> StepSafety:
    """Each frame's mean reported gap and speed must match the telemetry row of the same frame.

    ``frames`` maps a telemetry frame time to the (gap, planar speed) recomputed from the bytes.
    A decision row belongs to the first frame at or after its own time.  Rows before the first
    telemetry frame belong to it; a row with no frame fails.
    """
    times = sorted(frames)
    steps = [
        event
        for event in events
        if event.get("type") == "safety_decision"
        and event.get("hazard") in HAZARDS
        and event.get("forced_entry_control") is not True
        and (_number(event.get("t")) or 0.0) > 0.0
    ]
    if not times or not steps:
        return StepSafety({"step_rows_match_telemetry": False}, {})
    import bisect

    grouped: dict[float, list[tuple[float, float, float]]] = {}
    unmatched = 0
    for event in steps:
        t = _number(event.get("t"))
        gap = _number(event.get("gap_m"))
        speed = _number(event.get("speed_m_s"))
        if t is None or gap is None or speed is None:
            unmatched += 1
            continue
        index = bisect.bisect_left(times, t - 1e-6)
        if index >= len(times) or times[index] - t > TELEMETRY_FRAME_S + 1e-6:
            unmatched += 1
            continue
        aligned = _speed_at(times, frames, t - ROW_STATE_LAG_S)
        grouped.setdefault(times[index], []).append((gap, speed, aligned))
    worst_gap = 0.0
    worst_speed = 0.0
    for frame_t, reported in grouped.items():
        gap_bytes, _ = frames[frame_t]
        worst_gap = max(worst_gap, abs(sum(g for g, _, _ in reported) / len(reported) - gap_bytes))
        worst_speed = max(worst_speed, abs(sum(v - a for _, v, a in reported) / len(reported)))
    ok = unmatched == 0 and worst_gap <= GAP_TOLERANCE_M and worst_speed <= SPEED_TOLERANCE_M_S
    return StepSafety(
        {"step_rows_match_telemetry": ok},
        {
            "step_rows_unmatched": float(unmatched),
            "step_gap_max_error_m": worst_gap,
            "step_speed_max_error_m_s": worst_speed,
        },
    )


__all__ = [
    "ALLOW_PENDING_ENVELOPES",
    "GAP_TOLERANCE_M",
    "SPEED_TOLERANCE_M_S",
    "ActorEnvelope",
    "StepSafety",
    "step_rows_match_telemetry",
    "step_safety",
]
