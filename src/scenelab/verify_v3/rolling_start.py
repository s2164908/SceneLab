"""The vehicle capabilities start with the car already rolling (DEC-81).

Caps 8 and 9 command the car at 8-12 m/s; a car that starts from rest spends the first seconds
accelerating and the approach-speed and kept-speed checks would measure the launch, not the plan's
scenario.  The runtime releases the car at the commanded speed at t = 0 and writes what it did in the
episode receipt: ``rolling_starts.<car> = {released_speed_m_s, commanded_speed_m_s}``.  The receipt
is read, not trusted blindly: it must exist, the car must have been released at (nearly) the commanded
speed, and the commanded speed must be the goal's.  A receipt without the record (a bundle from before
DEC-81, or a reused output directory) fails.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

RELEASED_FRACTION: Final = 0.99
COMMANDED_MATCH_M_S: Final = 1e-3


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def rolling_start_failures(
    receipt: Mapping[str, Any] | None,
    goal: Mapping[str, Any] | None,
    car_id: str | None,
) -> list[str]:
    if receipt is None:
        return ["no_episode_receipt"]
    if car_id is None:
        return ["no_car_actor"]
    starts = receipt.get("rolling_starts")
    record = starts.get(car_id) if isinstance(starts, Mapping) else None
    if not isinstance(record, Mapping):
        return [f"rolling_start_not_recorded:{car_id}"]
    released = _number(record.get("released_speed_m_s"))
    commanded = _number(record.get("commanded_speed_m_s"))
    if released is None or commanded is None or commanded <= 0:
        return [f"rolling_start_malformed:{car_id}"]
    failures: list[str] = []
    if released < RELEASED_FRACTION * commanded:
        failures.append(f"released_below_command:{released:.3f}<{commanded:.3f}")
    command = (goal or {}).get("command")
    goal_speed = _number(command.get("speed_m_s")) if isinstance(command, Mapping) else None
    if goal_speed is None:
        failures.append("goal_without_command_speed")
    elif abs(goal_speed - commanded) > COMMANDED_MATCH_M_S:
        failures.append(f"commanded_differs_from_goal:{commanded:.3f}!={goal_speed:.3f}")
    return failures


__all__ = ["rolling_start_failures"]
