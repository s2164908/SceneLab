from __future__ import annotations

import importlib.util
import sys

import pytest

from scenelab.paths import repo_root
from scenelab.verify_v3.humanoid import GRAVITY, HumanoidAudit, HumanoidStep

_spec = importlib.util.spec_from_file_location(
    "stage31_momentum_tolerance", repo_root() / "scripts" / "stage31_momentum_tolerance.py"
)
assert _spec is not None and _spec.loader is not None
tolerance = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = tolerance
_spec.loader.exec_module(tolerance)

MASS = 78.4
DT = 0.005


def _standing(seconds: float = 4.0) -> HumanoidAudit:
    steps = [
        HumanoidStep(
            t=round(DT * (index + 1), 6),
            dt=DT,
            speed_m_s=0.0,
            allowed_speed_m_s=1.0,
            stabiliser_nm=1.0,
            distance_m=0.0,
            tilt_deg=0.0,
            vy=0.0,
            momentum_ns=(0.0, 0.0, 0.0),
            contact_impulse_ns=(0.0, MASS * GRAVITY * DT, 0.0),
            stabiliser_force_n=(0.0, 0.0, 0.0),
        )
        for index in range(int(seconds / DT))
    ]
    return HumanoidAudit(tuple(steps))


def test_epsilon_is_twice_the_largest_honest_excess_with_a_floor() -> None:
    assert tolerance.derive_epsilon([0.1, 0.4]) == pytest.approx(0.8)
    assert tolerance.derive_epsilon([0.05, 0.1]) == tolerance.FLOOR_NS


def test_the_cone_proxy_hides_a_force_below_the_friction_cone() -> None:
    audit = _standing()
    epsilon = 0.3
    caught = tolerance.smallest_caught_force(audit, MASS, 1.0, epsilon, friction_known=False)
    # the cone allows mu * weight, then the per-step excess has to exceed epsilon on top of it
    expected = MASS * GRAVITY + epsilon / DT
    assert caught is not None
    assert caught == pytest.approx(expected, rel=0.01)
    assert caught > tolerance.PROPULSION_REFERENCE_FORCE_N * 10


def test_a_known_friction_impulse_catches_a_force_of_epsilon_over_dt() -> None:
    audit = _standing()
    caught = tolerance.smallest_caught_force(audit, MASS, 1.0, 0.3, friction_known=True)
    assert caught == pytest.approx(0.3 / DT, rel=0.01)


def test_the_cumulative_horizontal_term_catches_a_sustained_force_the_per_step_cone_hides() -> None:
    audit = _standing()
    start = len(audit.steps) // 2
    big = tolerance._inject(audit, 450.0, start_index=start).momentum_balance(MASS, 1.0)
    small = tolerance._inject(audit, 100.0, start_index=start).momentum_balance(MASS, 1.0)
    assert max(big.horizontal_excess) == 0.0  # 450 N * 5 ms is inside the cone: per-step blind
    assert not big.passed  # the cumulative horizontal term sees 450 N s over the second
    assert small.passed  # 100 N sustained still passes today: the proxy's honest limit
