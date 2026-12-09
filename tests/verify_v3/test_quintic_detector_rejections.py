"""The quintic detector after the 5 % departure rule (lane A, 29 Oct): ramps, steps and ramps with
wander are still not quintics, at every amplitude and duration a car could use (lane E review)."""

from __future__ import annotations

import math

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.lane_change import QuinticFit, fit_quintic_lane_change, quintic

TOLERANCE = THRESHOLDS["lane_change_quintic_fit_tolerance_m"]
SHARE = THRESHOLDS["lane_change_quintic_acceleration_share"]
DRIFT = THRESHOLDS["lane_change_prestart_drift_max_m"]


def _path(shape, *, duration: float, amplitude: float, start: float = 2.0, wander: float = 0.0):
    times = [0.02 * i for i in range(1, 1500)]
    values = []
    for t in times:
        s = min(max((t - start) / duration, 0.0), 1.0)
        w = min(t / 1.8, 1.0)
        values.append(amplitude * shape(s) + wander * w * math.sin(math.pi * w))
    return times, values


def _accepted(fit: QuinticFit | None) -> bool:
    return (
        fit is not None
        and fit.residual_m <= TOLERANCE
        and fit.acceleration_share <= SHARE
        and fit.prestart_drift_m <= DRIFT
    )


def _step(s: float) -> float:
    return 0.0 if s <= 0 else 1.0


def _bang(s: float) -> float:
    return 2 * s * s if s < 0.5 else 1 - 2 * (1 - s) ** 2


SHAPES = {
    "linear": lambda s: s,
    "step": _step,
    "cosine": lambda s: (1 - math.cos(math.pi * s)) / 2,
    "cubic": lambda s: 3 * s * s - 2 * s**3,
    "bang": _bang,
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
@pytest.mark.parametrize("amplitude", [1.0, 2.0, 3.5])
@pytest.mark.parametrize("duration", [3.0, 8.0])
@pytest.mark.parametrize("wander", [0.0, 0.19])
def test_a_non_quintic_path_is_rejected_with_or_without_wander(
    shape: str, amplitude: float, duration: float, wander: float
) -> None:
    fit = fit_quintic_lane_change(
        *_path(SHAPES[shape], duration=duration, amplitude=amplitude, wander=wander)
    )
    assert not _accepted(fit), (shape, amplitude, duration, wander, fit)


@pytest.mark.parametrize(
    ("amplitude", "wander"),
    [(1.0, 0.0), (1.0, 0.03), (2.0, 0.0), (2.0, 0.08), (3.5, 0.0), (3.5, 0.08), (3.5, 0.15)],
)
@pytest.mark.parametrize("duration", [2.0, 3.0, 5.0])
def test_a_quintic_is_accepted_with_wander_below_the_departure_share(
    amplitude: float, wander: float, duration: float
) -> None:
    # The departure is max(2 cm, 5 % of the excursion): wander above that share (0.19 m on a 1-2 m
    # lane change) pulls the fitted start away and the honest quintic is rejected (a false reject,
    # never a false accept); 8 cm on a 2 m change and 15 cm on 3.5 m are inside it.
    fit = fit_quintic_lane_change(
        *_path(quintic, duration=duration, amplitude=amplitude, wander=wander)
    )
    assert _accepted(fit), (amplitude, duration, wander, fit)


def test_a_ramp_is_told_apart_by_its_acceleration_not_only_its_position() -> None:
    # At 2 m the best linear fit is 0.078 m, inside the 0.11 m tolerance: only the acceleration
    # share (>> 0.45) rejects it.  The tolerance alone is not the ramp detector.
    fit = fit_quintic_lane_change(*_path(SHAPES["linear"], duration=3.0, amplitude=2.0))
    assert fit is not None
    assert fit.residual_m < TOLERANCE
    assert fit.acceleration_share > 10 * SHARE
