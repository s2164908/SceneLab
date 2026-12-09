"""S3-B25: the doorway-flip repeat analysis (``scripts/stage3_doorway_flip_repeat.py``) reads the living-room doorway crossing from a launch's telemetry."""

from __future__ import annotations

import runpy
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODULE = runpy.run_path(str(REPO / "scripts" / "stage3_doorway_flip_repeat.py"))


def _row(
    t: float, x: float, up_y: float, rear_down: bool = True, y: float = 0.0635
) -> dict[str, str]:
    return {
        "t": str(t),
        "robot_x": str(x),
        "robot_y": str(y),
        "robot_z": "2.1",
        "speed_m_s": "0.6",
        "up_y": str(up_y),
        "wheel_grounded_fl": "1",
        "wheel_grounded_fr": "1",
        "wheel_grounded_rl": "1" if rear_down else "0",
        "wheel_grounded_rr": "1",
    }


def test_the_crossing_reports_the_smallest_up_y_the_airborne_rear_time_and_the_rise() -> None:
    crossing = MODULE["doorway_crossing"]
    ep = [
        _row(5.0 + 0.02 * i, 2.0 + 0.02 * i, 1.0) for i in range(40)
    ]  # approaching: x 2.0 to 2.78
    ep += [
        _row(5.8 + 0.02 * i, 2.9 + 0.01 * i, 0.9, rear_down=i >= 10, y=0.0635 + 0.001 * i)
        for i in range(50)
    ]
    result = crossing(ep)
    assert result["enters_at_s"] == 5.8
    assert result["min_up_y"] == 0.9
    assert result["rear_wheel_airborne_s"] == 0.2  # ten 0.02 s steps
    assert result["front_wheel_airborne_s"] == 0.0
    assert result["root_rose_m"] == 0.049
    assert result["speed_on_entry_m_s"] == 0.6


def test_a_launch_that_never_reaches_the_doorway_has_no_crossing() -> None:
    assert MODULE["doorway_crossing"]([_row(0.02 * i, 1.0, 1.0) for i in range(20)]) is None
