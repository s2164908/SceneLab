from __future__ import annotations

from scenelab.verify_v3.humanoid import GRAVITY, HumanoidAudit, HumanoidStep

MASS = 78.4
DT = 0.005
WEIGHT_NS = MASS * GRAVITY * DT


def _audit(plan: list[tuple[float, float]]) -> HumanoidAudit:
    """``plan`` is (J_y, horizontal dp) per step; the vertical balance is exact, so only the
    horizontal term is under test."""
    steps = []
    px = 0.0
    py = 0.0
    for index, (j_y, dp_h) in enumerate(plan):
        px += dp_h
        py += j_y - WEIGHT_NS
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


def _run(touchdown: list[tuple[float, float]]) -> list[tuple[float, float]]:
    standing = [(WEIGHT_NS, 0.0)] * 40
    flight = [(0.0, 0.0)] * 40
    stance = [(WEIGHT_NS, 0.0)] * 40
    return [*standing, *flight, *touchdown, *stance]


def _excess(plan: list[tuple[float, float]]) -> float:
    return max(_audit(plan).momentum_balance(MASS).horizontal_excess)


def test_pre_touch_horizontal_momentum_before_the_first_impulse_is_covered_by_the_next_cone() -> (
    None
):
    # seed 22: 0.9 N s horizontal on the last flight step, the landing impulse (6 N s) one row later
    honest = _run([(0.0, 0.9), (6.1, 0.0), (6.0, 0.0)])
    assert _excess(honest) == 0.0


def test_a_first_touch_row_with_a_small_impulse_is_covered_too() -> None:
    # seed 33: 1.1 N s horizontal on the first row that has any impulse (0.48), 7.4 one row later
    honest = _run([(0.476, 1.1), (7.4, 0.0), (7.0, 0.0)])
    assert _excess(honest) == 0.0


def test_a_hidden_force_in_mid_flight_still_fails() -> None:
    forged = [(WEIGHT_NS, 0.0)] * 40 + [(0.0, 0.0)] * 20 + [(0.0, 1.0)] + [(0.0, 0.0)] * 20
    forged += [(6.1, 0.0)] * 5 + [(WEIGHT_NS, 0.0)] * 40
    assert _excess(forged) > 0.6


def test_a_hidden_force_at_onset_larger_than_the_next_cone_still_fails() -> None:
    # the landing impulse is only 0.3 N s, so the cone is 0.3: a 5 N s kick is not covered
    forged = _run([(0.0, 5.0), (0.3, 0.0), (WEIGHT_NS, 0.0)])
    assert _excess(forged) > 0.6


def test_mid_stance_keeps_its_own_cone() -> None:
    # contact before the step: no extension, a 10 N s horizontal kick above the cone fails
    forged = [(WEIGHT_NS, 0.0)] * 40 + [(WEIGHT_NS, 10.0)] + [(WEIGHT_NS, 0.0)] * 40
    assert _excess(forged) > 0.6
