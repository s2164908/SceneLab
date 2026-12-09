"""Caps 8 and 9: the receipt must record that the car started rolling at the commanded speed."""

from __future__ import annotations

from scenelab.verify_v3.rolling_start import rolling_start_failures

GOAL = {"command": {"kind": "straight", "speed_m_s": 10.0}}


def _receipt(released: float = 10.0, commanded: float = 10.0) -> dict:
    return {
        "rolling_starts": {
            "car": {"released_speed_m_s": released, "commanded_speed_m_s": commanded}
        }
    }


def test_a_car_released_at_the_goals_commanded_speed_passes() -> None:
    assert rolling_start_failures(_receipt(), GOAL, "car") == []
    assert rolling_start_failures(_receipt(released=9.95), GOAL, "car") == []  # within 1 %


def test_a_held_or_slow_start_fails() -> None:
    held = rolling_start_failures(_receipt(released=0.0), GOAL, "car")
    assert held == ["released_below_command:0.000<10.000"]
    assert rolling_start_failures(_receipt(released=9.8), GOAL, "car")


def test_a_receipt_without_the_record_fails_closed() -> None:
    assert rolling_start_failures({}, GOAL, "car") == ["rolling_start_not_recorded:car"]
    assert rolling_start_failures({"rolling_starts": {}}, GOAL, "car")
    assert rolling_start_failures({"rolling_starts": {"other": {}}}, GOAL, "car")
    assert rolling_start_failures(None, GOAL, "car") == ["no_episode_receipt"]
    assert rolling_start_failures(_receipt(), GOAL, None) == ["no_car_actor"]


def test_a_commanded_speed_that_is_not_the_goals_fails() -> None:
    failures = rolling_start_failures(_receipt(released=8.0, commanded=8.0), GOAL, "car")
    assert failures == ["commanded_differs_from_goal:8.000!=10.000"]
    assert rolling_start_failures(_receipt(), {"command": {"kind": "straight"}}, "car") == [
        "goal_without_command_speed"
    ]


def test_a_malformed_record_fails() -> None:
    bad = {"rolling_starts": {"car": {"released_speed_m_s": "fast", "commanded_speed_m_s": 10.0}}}
    assert rolling_start_failures(bad, GOAL, "car") == ["rolling_start_malformed:car"]
