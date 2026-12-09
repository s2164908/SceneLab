"""DEC-110: everything RC1 re-derives is lock data, with today's behaviour as the default.

The four momentum tolerances, the friction default and the lookahead rule (``steps`` | ``geometric``)
live in ``THRESHOLDS``; the verifier reads them at call time.  (The bridge-lip allowance was withdrawn:
the raw bytes refute its premise, see ``test_rc1_switches_bundles.py``.)
"""

from __future__ import annotations

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.humanoid import (
    GRAVITY,
    HumanoidAudit,
    HumanoidStep,
    StepProximity,
)

# built around the pre-RC1 momentum bounds and the 9-step window (conftest.pre_rc1_momentum)
pytestmark = pytest.mark.usefixtures("pre_rc1_momentum")

MASS = 78.4
DT = 0.005
WEIGHT_NS = MASS * GRAVITY * DT


def _audit(plan: list[tuple[float, ...]], *, px0: float = 0.0) -> HumanoidAudit:
    """``plan`` is (J_y, horizontal dp[, hidden vertical dp]) per step; the vertical balance is
    exact unless the third number says otherwise."""
    steps = []
    px, py = px0, 0.0
    for index, (j_y, dp_h, *hidden) in enumerate(plan):
        px += dp_h
        py += j_y - WEIGHT_NS + (hidden[0] if hidden else 0.0)
        steps.append(
            HumanoidStep(
                t=round(DT * (index + 1), 6),
                dt=DT,
                speed_m_s=0.5,
                allowed_speed_m_s=1.0,
                stabiliser_nm=1.0,
                distance_m=0.0,
                tilt_deg=0.0,
                vy=0.0,
                momentum_ns=(px, py, 0.0),
                contact_impulse_ns=(0.0, j_y, 0.0),
                stabiliser_force_n=(0.0, 0.0, 0.0),
            )
        )
    return HumanoidAudit(tuple(steps))


STANCE = [(WEIGHT_NS, 0.0)] * 40
FLIGHT = [(0.0, 0.0)] * 40


# --- (a) the four tolerances and the friction default are lock values ---------------------------


def test_the_unchanged_defaults() -> None:
    # the bounds themselves moved at RC1 (test_rc1_thresholds.py); the window and the friction default did not
    assert THRESHOLDS["momentum_cumulative_window_steps"] == 200
    assert THRESHOLDS["humanoid_friction_mu_default"] == 1.0


def _horizontal_kick(excess: float) -> HumanoidAudit:
    """A horizontal change `excess` N s beyond the friction cone of a standing step."""
    return _audit([*STANCE, (WEIGHT_NS, WEIGHT_NS + excess), *STANCE])


def test_the_horizontal_tolerance_is_read_from_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    audit = _horizontal_kick(0.5)
    assert audit.momentum_balance(MASS).passed  # 0.5 <= 0.60
    monkeypatch.setitem(THRESHOLDS, "momentum_epsilon_horizontal_ns", 0.2)
    assert not audit.momentum_balance(MASS).passed
    monkeypatch.setitem(THRESHOLDS, "momentum_epsilon_horizontal_ns", 0.6)
    assert audit.momentum_balance(MASS).passed


def test_the_vertical_tolerance_is_read_from_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    audit = _audit([*STANCE, (WEIGHT_NS, 0.0, 0.25), (WEIGHT_NS, 0.0, -0.25), *STANCE])
    assert audit.momentum_balance(MASS).passed  # 0.25 <= 0.30
    monkeypatch.setitem(THRESHOLDS, "momentum_epsilon_vertical_ns", 0.1)
    assert not audit.momentum_balance(MASS).passed


def test_the_cumulative_vertical_bound_is_read_from_the_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 0.2 N s of hidden vertical impulse per step for 12 steps: each under 0.30, the sum 2.4 > 2.0
    audit = _audit([*STANCE, *[(WEIGHT_NS, 0.0, 0.2)] * 12, *STANCE])
    assert not audit.momentum_balance(MASS).passed
    monkeypatch.setitem(THRESHOLDS, "momentum_cumulative_vertical_ns", 3.0)
    assert audit.momentum_balance(MASS).passed


def test_the_cumulative_horizontal_bound_and_window_are_read_from_the_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 0.5 N s of horizontal drift per step for 100 steps = 50 N s inside any 1 s window
    audit = _audit([*STANCE, *[(WEIGHT_NS, 0.5)] * 100, *STANCE])
    balance = audit.momentum_balance(MASS)
    assert balance.cumulative_horizontal == pytest.approx(50.0, abs=0.1)
    monkeypatch.setitem(THRESHOLDS, "momentum_cumulative_horizontal_ns", 40.0)
    assert not audit.momentum_balance(MASS).passed
    # a 20-step window sees at most 10 N s
    monkeypatch.setitem(THRESHOLDS, "momentum_cumulative_window_steps", 20)
    assert audit.momentum_balance(MASS).cumulative_horizontal == pytest.approx(10.0, abs=0.1)
    assert audit.momentum_balance(MASS).passed


def test_the_friction_default_is_read_from_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    # a 3 N s horizontal change under a 6 N s touchdown: inside the cone at mu 1, outside at mu 0.1
    plan = [*STANCE, *FLIGHT, (6.0, 3.0), (6.0, 0.0), *STANCE]
    audit = _audit(plan)
    assert audit.momentum_balance(MASS).passed
    monkeypatch.setitem(THRESHOLDS, "humanoid_friction_mu_default", 0.1)
    assert not audit.momentum_balance(MASS).passed


# --- (b1) the geometric lookahead ---------------------------------------------------------------


def _lead(steps: int) -> list[tuple[float, float]]:
    """A 0.87 N s push on a flight step, `steps` steps before the first reported impulse (0.51)."""
    return [
        *STANCE,
        *FLIGHT,
        (0.0, 0.87),
        *[(0.0, 0.0)] * (steps - 1),
        (0.51, 0.0),
        (1.11, 0.0),
        (6.0, 0.0),
        *STANCE,
    ]


def _proximity(plan: list[tuple[float, ...]], near_from: int, near_to: int) -> StepProximity:
    flags = tuple(near_from <= index < near_to for index in range(len(plan)))
    return StepProximity(support=flags)


PUSH_AT = 80  # index of the push step in `_lead`


def test_steps_rule_ignores_the_proximity_flags() -> None:
    plan = _lead(14)  # beyond 9 steps: fails under the steps rule
    near = _proximity(plan, 0, len(plan))
    assert not _audit(plan).momentum_balance(MASS, proximity=near).passed


def test_geometric_rule_follows_the_foot_to_the_touchdown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(THRESHOLDS, "momentum_lookahead_rule", "geometric")
    plan = _lead(14)
    audit = _audit(plan)
    # the foot is within the contact offset of the ground from the push to the touchdown: covered
    near = _proximity(plan, PUSH_AT, PUSH_AT + 20)
    balance = audit.momentum_balance(MASS, proximity=near)
    assert balance.passed
    assert balance.lookahead_absorbed_steps >= 1


def test_geometric_rule_needs_the_foot_near_a_surface_at_the_push(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(THRESHOLDS, "momentum_lookahead_rule", "geometric")
    plan = _lead(6)  # within 9 steps: the steps rule would cover it, geometric needs the geometry
    audit = _audit(plan)
    far = _proximity(plan, 0, 0)
    assert not audit.momentum_balance(MASS, proximity=far).passed
    assert not audit.momentum_balance(MASS).passed  # no proximity at all: fails closed
    near = _proximity(plan, PUSH_AT, PUSH_AT + 8)
    assert audit.momentum_balance(MASS, proximity=near).passed


def test_geometric_rule_stops_where_the_foot_left_the_surface(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(THRESHOLDS, "momentum_lookahead_rule", "geometric")
    plan = _lead(14)
    audit = _audit(plan)
    # near for only 4 steps from the push: the touchdown 14 steps on is out of reach
    gap = _proximity(plan, PUSH_AT, PUSH_AT + 4)
    assert not audit.momentum_balance(MASS, proximity=gap).passed


def test_geometric_reach_is_capped_by_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(THRESHOLDS, "momentum_lookahead_rule", "geometric")
    monkeypatch.setitem(THRESHOLDS, "momentum_geometric_lookahead_max_steps", 10)
    plan = _lead(14)
    near = _proximity(plan, PUSH_AT, PUSH_AT + 20)
    assert not _audit(plan).momentum_balance(MASS, proximity=near).passed
    monkeypatch.setitem(THRESHOLDS, "momentum_geometric_lookahead_max_steps", 40)
    assert _audit(plan).momentum_balance(MASS, proximity=near).passed


def test_geometric_cone_is_still_bounded_by_the_touchdown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(THRESHOLDS, "momentum_lookahead_rule", "geometric")
    plan = [*STANCE, *FLIGHT, (0.0, 20.0), (0.0, 0.0), (6.0, 0.0), *STANCE]
    near = _proximity(plan, 0, len(plan))
    balance = _audit(plan).momentum_balance(MASS, proximity=near)
    assert max(balance.horizontal_excess) == pytest.approx(14.0, abs=0.1)  # 20 - mu * 6
