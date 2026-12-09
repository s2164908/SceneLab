"""DEC-75 amended: on a lightly loaded step the horizontal cone looks up to 9 steps ahead (third amendment)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.humanoid import HumanoidAudit
from tests.verify_v3.test_touchdown_onset import MASS, WEIGHT_NS, _audit

# built around the pre-RC1 momentum bounds and the 9-step window (conftest.pre_rc1_momentum)
pytestmark = pytest.mark.usefixtures("pre_rc1_momentum")

EPSILON_HORIZONTAL_NS = 0.60  # the pre-RC1 bounds (conftest.PRE_RC1_MOMENTUM), read at import
CUMULATIVE_HORIZONTAL_NS = 400.0
FLIGHT = [(0.0, 0.0)] * 40
STANCE = [(WEIGHT_NS, 0.0)] * 40


def _plan(touchdown: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return [*STANCE, *FLIGHT, *touchdown, *STANCE]


def _balance(plan: list[tuple[float, float]]):
    return _audit(plan).momentum_balance(MASS)


def test_friction_four_steps_before_the_loading_ramp_is_covered() -> None:
    # cap 6 s303 shape: 1.1 N s horizontal on a J = 0 step, the first reported impulse 4 steps later
    plan = _plan([(0.0, 1.1), (0.0, 0.0), (0.0, 0.0), (0.0, 0.0), (0.83, 0.0), (6.0, 0.0)])
    balance = _balance(plan)
    assert balance.passed
    assert balance.lookahead_absorbed_steps >= 1 and balance.lookahead_rescued_steps >= 1
    assert balance.lookahead_absorbed_max_ns == pytest.approx(1.1, abs=0.01)  # the whole push


def _lead(steps: int) -> list[tuple[float, float]]:
    """A 0.87 N s push on a flight step, `steps` steps before the first reported impulse (0.51)."""
    return _plan(
        [(0.0, 0.87)] + [(0.0, 0.0)] * (steps - 1) + [(0.51, 0.0), (1.11, 0.0), (6.0, 0.0)]
    )


def test_a_nine_step_lead_ramp_is_absorbed_and_a_ten_step_one_is_not() -> None:
    # third amendment: int 103 cap 6 s301 / s303 / s308 show a 7-9 step lag before the first reported
    # impulse; 9 steps (45 ms) is the last widening before RC1, so a 10-step lead fails
    nine = _balance(_lead(9))
    assert nine.passed
    assert max(nine.horizontal_excess) == pytest.approx(0.36, abs=0.01)  # 0.87 - 0.51
    ten = _balance(_lead(10))
    assert max(ten.horizontal_excess) > EPSILON_HORIZONTAL_NS


def test_the_lookahead_is_nine_steps_in_the_lock() -> None:
    assert THRESHOLDS["momentum_onset_lookahead_steps"] == 9


def test_the_cost_per_window_is_bounded_by_the_largest_reported_impulse() -> None:
    # each light step may hide mu x (largest J within 9 steps) + 0.60: a 1.2 N s push before a 6 N s
    # touchdown passes, an 8 N s push when only a 1.11 N s ramp is in reach does not
    assert _balance(_plan([(0.0, 1.2), (0.0, 0.0), (0.51, 0.0), (1.11, 0.0), (6.0, 0.0)])).passed
    over = _plan([(0.0, 8.0)] + [(0.0, 0.0)] * 3 + [(0.51, 0.0), (1.11, 0.0)])
    assert max(_balance(over).horizontal_excess) > EPSILON_HORIZONTAL_NS


def test_light_contact_in_the_middle_of_a_ramp_is_covered() -> None:
    # cap 5 s308 shape: J 0.1 with a 0.83 N s horizontal change, 0.75 two steps later
    plan = _plan([(0.1, 0.0), (0.11, 0.83), (0.29, 0.0), (0.75, 0.0), (3.0, 0.0)])
    assert max(_balance(plan).horizontal_excess) <= EPSILON_HORIZONTAL_NS


def test_a_stance_push_still_fails() -> None:
    # J >= 1: keeps its own cone, a 10 N s kick above it fails even with a bigger J next to it
    forged = [*STANCE, (WEIGHT_NS, 10.0), (12.0, 0.0), *STANCE]
    assert max(_balance(forged).horizontal_excess) > EPSILON_HORIZONTAL_NS


def test_a_push_in_flight_with_no_touchdown_within_four_steps_still_fails() -> None:
    forged = [*STANCE, *FLIGHT, (0.0, 1.0), *FLIGHT, *STANCE]
    assert max(_balance(forged).horizontal_excess) > EPSILON_HORIZONTAL_NS


def test_the_cost_is_bounded_by_the_touchdowns_cone() -> None:
    # a 20 N s kick before a 6 N s touchdown is not hidden: the cone is mu * 6
    forged = _plan([(0.0, 20.0), (0.0, 0.0), (6.0, 0.0)])
    assert max(_balance(forged).horizontal_excess) == pytest.approx(14.0, abs=0.1)


def test_a_sustained_push_across_a_flight_window_is_caught_by_the_cumulative_bound() -> None:
    # 0.5 N s of horizontal push per step (each under the per-step bound once the cone lifts it)
    # for 180 steps of repeated 4-step flights: the per-step term passes, the 1 s sum does not
    cycle = [(0.0, 0.5)] * 4 + [(6.0, 0.0)]
    forged = [*STANCE] + cycle * 180
    balance = _balance(forged)
    assert max(balance.horizontal_excess) <= EPSILON_HORIZONTAL_NS
    window_ns = 0.5 * 4 * 40  # 40 cycles inside the 200-step window
    assert balance.cumulative_horizontal >= 0.9 * window_ns
    big = [*STANCE] + ([(0.0, 5.0)] * 4 + [(60.0, 0.0)]) * 180  # 20 N s per cycle, under mu * 60
    assert _balance(big).cumulative_horizontal > CUMULATIVE_HORIZONTAL_NS


INT81 = Path("/data/scenelab-tmp/lane-b/int81/artifacts")
EVENTS = [
    ("cap5", 305),
    ("cap5", 308),
    ("cap6", 302),
    ("cap6", 303),
    ("cap6", 304),
    ("cap6", 305),
    ("cap6", 308),
]


@pytest.mark.skipif(not INT81.is_dir(), reason="lane B's int-81 bundles are not on this host")
@pytest.mark.parametrize(("cap", "seed"), EVENTS)
def test_the_int81_horizontal_events_pass(cap: str, seed: int) -> None:
    bundle = INT81 / f"stage31-hum-batch-{cap}-s{seed}"
    mass = json.loads((bundle / "humanoid_manifest.json").read_text())["mass_kg"]
    audit = HumanoidAudit.parse(bundle / "humanoid_steps.jsonl")
    balance = audit.momentum_balance(mass)
    assert max(balance.horizontal_excess) <= EPSILON_HORIZONTAL_NS
    assert balance.lookahead_rescued_steps >= 1
    assert math.isfinite(balance.lookahead_absorbed_max_ns)
