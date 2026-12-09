"""DEC-118: friction's vertical component on a sloped static surface (lock switch, default off).

``ContactEvent`` reports the normal impulse only, so on the 8 degree approach ramps of a bridge the
vertical part of friction, up to ``mu |J_n| sin(theta)``, is invisible to the vertical balance.  With
``momentum_slope_friction_allowance`` on, a step whose foot lies within the contact offset of a
sloped static surface explains a vertical residual up to that bound (the same family as DEC-74's
side-contact allowance); the cumulative 1 s window sees the reduced residual.
"""

from __future__ import annotations

import math

import pytest

from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.humanoid import (
    GRAVITY,
    HumanoidAudit,
    HumanoidStep,
    StepProximity,
)
from scenelab.verify_v3.support_proximity import (
    FootCollider,
    ramp_boxes,
    step_proximity,
)

# built around the pre-RC1 momentum bounds and the 9-step window (conftest.pre_rc1_momentum)
pytestmark = pytest.mark.usefixtures("pre_rc1_momentum")

MASS = 78.4
DT = 0.005
WEIGHT_NS = MASS * GRAVITY * DT
SIN8 = math.sin(math.radians(8.0))


def _audit(plan: list[tuple[float, float]]) -> HumanoidAudit:
    """``plan`` is (J_y, hidden vertical dp) per step; the balance is otherwise exact."""
    steps = []
    py = 0.0
    for index, (j_y, hidden) in enumerate(plan):
        py += j_y - WEIGHT_NS + hidden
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
                momentum_ns=(0.0, py, 0.0),
                contact_impulse_ns=(0.0, j_y, 0.0),
                stabiliser_force_n=(0.0, 0.0, 0.0),
            )
        )
    return HumanoidAudit(tuple(steps))


def _slope(count: int, sin: float, start: int = 0, stop: int | None = None) -> StepProximity:
    stop = count if stop is None else stop
    return StepProximity(
        support=tuple(True for _ in range(count)),
        slope_sin=tuple(sin if start <= i < stop else 0.0 for i in range(count)),
    )


STANCE = [(WEIGHT_NS, 0.0)] * 30


@pytest.fixture
def switch_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(THRESHOLDS, "momentum_slope_friction_allowance", True)


def test_the_ramp_constants() -> None:
    # the switch itself is on at RC1 (test_rc1_thresholds.py); the module runs with it off unless a test turns it on
    assert THRESHOLDS["momentum_ramp_slope_deg"] == 8.0
    assert THRESHOLDS["momentum_ramp_thickness_m"] == 0.06


def test_the_switch_off_ignores_the_slope_flags() -> None:
    plan = [*STANCE, (WEIGHT_NS, 0.5), *STANCE]
    audit = _audit(plan)
    plain = audit.momentum_balance(MASS)
    flagged = audit.momentum_balance(MASS, proximity=_slope(len(plan), SIN8))
    assert flagged == plain
    assert not plain.passed  # 0.5 > 0.30


def test_a_flat_ground_step_gets_no_allowance(switch_on: None) -> None:
    plan = [*STANCE, (WEIGHT_NS, 0.5), *STANCE]
    balance = _audit(plan).momentum_balance(MASS, proximity=_slope(len(plan), 0.0))
    assert not balance.passed
    assert max(balance.vertical) == pytest.approx(0.5, abs=1e-6)


def test_a_step_without_the_record_gets_no_allowance(switch_on: None) -> None:
    plan = [*STANCE, (WEIGHT_NS, 0.5), *STANCE]
    assert not _audit(plan).momentum_balance(MASS).passed


def test_an_8_degree_ramp_step_is_bounded_by_mu_j_sin_theta(switch_on: None) -> None:
    bound = WEIGHT_NS * SIN8  # mu = 1, |J| = the weight impulse
    plan = [*STANCE, (WEIGHT_NS, bound * 0.9), *STANCE]
    balance = _audit(plan).momentum_balance(MASS, proximity=_slope(len(plan), SIN8))
    assert balance.passed
    assert max(balance.vertical) == pytest.approx(0.0, abs=1e-6)
    # beyond the bound only the excess is left
    plan = [*STANCE, (WEIGHT_NS, bound + 0.45), *STANCE]
    balance = _audit(plan).momentum_balance(MASS, proximity=_slope(len(plan), SIN8))
    assert max(balance.vertical) == pytest.approx(0.45, abs=1e-6)
    assert not balance.passed  # 0.45 > 0.30


def test_the_bound_uses_the_whole_impulse_vector_and_the_mu_argument(switch_on: None) -> None:
    audit = _audit([*STANCE, (WEIGHT_NS, 0.2), *STANCE])
    steps = list(audit.steps)
    j = steps[len(STANCE)]
    steps[len(STANCE)] = HumanoidStep(
        **{**j.__dict__, "contact_impulse_ns": (0.6, j.contact_impulse_ns[1], 0.0)}
    )  # type: ignore[index]
    # |J| = hypot(0.6, 3.85) is slightly above J_y, mu 0.05: 0.05 * 3.9 * 0.139 = 0.027 < 0.2
    balance = HumanoidAudit(tuple(steps)).momentum_balance(
        MASS, mu=0.05, proximity=_slope(len(steps), SIN8)
    )
    assert max(balance.vertical) > 0.15


def test_the_cumulative_window_sees_the_reduced_residual(switch_on: None) -> None:
    # 12 steps of 0.25 N s hidden vertical impulse on a ramp: each under 0.30, the sum 3.0 > 2.0
    plan = [*STANCE, *[(WEIGHT_NS, 0.25)] * 12, *STANCE]
    audit = _audit(plan)
    assert not audit.momentum_balance(MASS).passed
    ramp = _slope(len(plan), SIN8, start=len(STANCE), stop=len(STANCE) + 12)
    balance = audit.momentum_balance(MASS, proximity=ramp)
    assert balance.passed
    assert balance.cumulative_vertical == pytest.approx(0.0, abs=1e-6)


def test_an_injected_vertical_push_beyond_the_bound_still_fails(switch_on: None) -> None:
    plan = [*STANCE, (WEIGHT_NS, 5.0), *STANCE]  # a 5 N s upward push on a ramp step
    balance = _audit(plan).momentum_balance(MASS, proximity=_slope(len(plan), SIN8))
    assert not balance.passed
    assert max(balance.vertical) > 4.0


def test_a_sustained_push_on_the_ramp_is_still_caught_by_the_window(switch_on: None) -> None:
    # 0.9 N s hidden every step for 60 steps: the allowance (0.536 per step) leaves 0.36 each
    plan = [*STANCE, *[(WEIGHT_NS, 0.9)] * 60, *STANCE]
    ramp = _slope(len(plan), SIN8, start=len(STANCE), stop=len(STANCE) + 60)
    assert not _audit(plan).momentum_balance(MASS, proximity=ramp).passed


def test_the_allowance_is_recorded(switch_on: None) -> None:
    bound = WEIGHT_NS * SIN8
    plan = [*STANCE, (WEIGHT_NS, bound * 0.5), *STANCE]
    balance = _audit(plan).momentum_balance(MASS, proximity=_slope(len(plan), SIN8))
    assert balance.slope_allowance_steps == 1
    assert balance.slope_allowance_total_ns == pytest.approx(bound * 0.5, abs=1e-6)


# --- the geometry: 8 degree approach ramps from the build manifest ---------------------------------


def _manifest() -> dict:
    return {
        "bodies": [
            {
                "id": "hazard_1",
                "collection": "hazards",
                "role": "bridge",
                "collider_type": "BoxCollider",
                "collider_size_m": [1.2, 0.1, 12.0],
                "initial_position": [0.0, 0.05, 23.0],
                "initial_yaw_deg": 0.0,
                "parts": [{"rotation_xyzw": [0, 0, 0, 1], "offset_m": [0, 0, 0]}],
            }
        ],
        "as_built": {"hazards": [{"id": "bridge:hazard_1", "kind": "bridge", "slope_deg": 0.0}]},
    }


FOOT = FootCollider(offset=(0.0, -0.0375, 0.045), half=(0.095, 0.0375, 0.14))
IDENTITY = (0.0, 0.0, 0.0, 1.0)


def test_a_flat_bridge_gets_two_ramps_with_the_declared_slope() -> None:
    boxes = ramp_boxes(_manifest(), slope_deg=8.0, thickness_m=0.06)
    assert len(boxes) == 2
    assert all(box.kind == "ramp" for box in boxes)
    assert all(box.slope_sin == pytest.approx(SIN8) for box in boxes)
    # the near ramp climbs from the ground at z = 17 - 0.1/tan(8 deg) = 16.288 to the deck end z = 17
    near = min(boxes, key=lambda box: box.center[2])
    run = 0.1 / math.tan(math.radians(8.0))
    assert near.center[2] == pytest.approx(17.0 - run / 2, abs=0.02)


def test_a_sloped_bridge_gets_no_ramp_record() -> None:
    manifest = _manifest()
    manifest["as_built"]["hazards"][0]["slope_deg"] = 20.0
    assert ramp_boxes(manifest, slope_deg=8.0, thickness_m=0.06) == []


def _slope_flags(link: tuple[float, float, float]) -> tuple[float, ...]:
    track = [(0.0, link, IDENTITY), (0.02, link, IDENTITY)]
    boxes = ramp_boxes(_manifest(), slope_deg=8.0, thickness_m=0.06)
    return step_proximity(
        [0.0, 0.01, 0.02], {"foot_l": track}, {"foot_l": FOOT}, boxes, 0.02
    ).slope_sin


def test_a_foot_on_the_ramp_reads_its_slope_and_a_foot_far_away_reads_none() -> None:
    # the sole's lowest point at the ramp's mid-run top surface: y = 0.05, z = 16.64
    on_ramp = _slope_flags((0.0, 0.05 + 0.075, 16.64 - 0.045 + 0.14 * 0))
    assert max(on_ramp) == pytest.approx(SIN8)
    far = _slope_flags((0.0, 0.075, 5.0))
    assert max(far) == 0.0
