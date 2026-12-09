from __future__ import annotations

import pytest

from scenelab.verify_v3.humanoid import GRAVITY, CarriedMass, HumanoidAudit, HumanoidStep

# A 0.4 kg box is 3.9 N s over one second: over the old 2.0 cumulative bound, inside the RC1 bound 6.05 (a 0.6 kg unexplained
# mass is below the cumulative vertical detection limit, rc1_thresholds_draft.md), so the carried-mass logic is tested
# under the bounds it was written against.
pytestmark = pytest.mark.usefixtures("pre_rc1_momentum")

MASS = 78.4
BOX = 0.4
DT = 0.005


def _audit(support_mass: float) -> HumanoidAudit:
    """Standing still: the ground impulse per step carries ``support_mass``."""
    steps = [
        HumanoidStep(
            t=round(0.005 * (index + 1), 6),
            dt=DT,
            speed_m_s=0.0,
            allowed_speed_m_s=1.0,
            stabiliser_nm=1.0,
            distance_m=0.0,
            tilt_deg=0.0,
            vy=0.0,
            momentum_ns=(0.0, 0.0, 0.0),
            contact_impulse_ns=(0.0, support_mass * GRAVITY * DT, 0.0),
            stabiliser_force_n=(0.0, 0.0, 0.0),
        )
        for index in range(400)
    ]
    return HumanoidAudit(tuple(steps))


def _carried() -> list[CarriedMass]:
    return [CarriedMass(BOX, 0.0, float("inf"), lambda t: (0.0, 0.0, 0.0))]


def test_a_jointed_box_adds_its_weight_to_the_system_while_the_joint_stands() -> None:
    audit = _audit(MASS + BOX)
    assert not audit.momentum_balance(MASS).passed  # the humanoid alone cannot explain it
    assert audit.momentum_balance(MASS, carried=_carried()).passed


def test_the_box_weight_is_not_added_outside_the_joint_window() -> None:
    audit = _audit(MASS)
    later = [CarriedMass(BOX, 10.0, float("inf"), lambda t: (0.0, 0.0, 0.0))]
    assert audit.momentum_balance(MASS, carried=later).passed


def test_an_audit_that_already_holds_the_box_momentum_is_not_counted_twice() -> None:
    # The audit is level (its momentum column holds whatever the box does), the box accelerates
    # 0 -> 1 m/s over one second.  Counting the box's momentum again opens a horizontal gap of
    # BOX * dv; trusting the audit (the manifest flag) leaves none.
    audit = _audit(MASS + BOX)

    def velocity(t: float) -> tuple[float, float, float]:
        return (min(1.0, t), 0.0, 0.0)

    again = [CarriedMass(BOX, 0.0, float("inf"), velocity, False)]
    once = [CarriedMass(BOX, 0.0, float("inf"), velocity, True)]
    assert max(audit.momentum_balance(MASS, 0.0, once).horizontal_excess) == 0.0
    assert max(audit.momentum_balance(MASS, 0.0, again).horizontal_excess) > 0.0
