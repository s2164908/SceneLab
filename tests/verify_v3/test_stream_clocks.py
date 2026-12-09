from __future__ import annotations

from pathlib import Path

from scenelab.verify_v3.clocks import clock_failures
from scenelab.verify_v3.joint import JointEvent, JointEvents
from scenelab.verify_v3.step_safety import step_rows_match_telemetry
from scenelab.verify_v3.telemetry import Telemetry


def _telemetry(tmp_path: Path, *, first: float = -0.06, last: float = 0.2) -> Telemetry:
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    frame = 1
    t = first
    while t <= last + 1e-9:
        rows.append(f"{frame},{t:.6f},a,body,dynamic_actor,0,0,{t:.6f},0,0,1,0,0,0,active")
        frame += 1
        t = round(t + 0.02, 6)
    path = tmp_path / "actors.csv"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return Telemetry.parse(path)


def _decisions(start: float, end: float) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    t = start
    while t <= end + 1e-9:
        out.append({"type": "safety_decision", "t": round(t, 6), "hazard": "cliff"})
        t += 0.005
    return out


def test_streams_on_the_telemetry_clock_pass(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path)
    events = _decisions(-0.075, 0.2)
    joint = JointEvents((JointEvent("created", 0.04, "box"), JointEvent("removed", 0.1, "box")))
    assert clock_failures(telemetry, safety_events=events, joint_events=joint) == []


def test_a_safety_stream_stamped_with_the_preroll_clock_ends_early(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, first=-2.06, last=1.0)
    early = _decisions(-2.075, -0.0)  # a stream that ends one pre-roll (2.08 s) short
    failures = clock_failures(telemetry, safety_events=early)
    assert "safety_events_ends_off_the_telemetry_clock" in failures


def test_a_joint_event_off_the_frame_grid_fails(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path)
    joint = JointEvents((JointEvent("created", 0.045, "box"),))
    assert "joint_events_off_the_frame_grid" in clock_failures(telemetry, joint_events=joint)


def test_a_telemetry_without_a_frame_at_zero_fails(tmp_path: Path) -> None:
    telemetry = _telemetry(tmp_path, first=0.01, last=0.21)
    assert "telemetry_has_no_frame_at_t0" in clock_failures(telemetry)


def test_a_decision_row_must_match_the_telemetry_frame_it_is_stamped_in() -> None:
    frames = {0.02: (5.0, 1.0), 0.04: (4.9, 1.0)}
    ok = [
        {"type": "safety_decision", "t": 0.015, "hazard": "cliff", "gap_m": 5.05, "speed_m_s": 1.1},
        {"type": "safety_decision", "t": 0.035, "hazard": "cliff", "gap_m": 4.95, "speed_m_s": 0.9},
    ]
    shifted = [
        {"type": "safety_decision", "t": 0.015, "hazard": "cliff", "gap_m": 7.4, "speed_m_s": 1.0},
        {"type": "safety_decision", "t": 0.035, "hazard": "cliff", "gap_m": 7.3, "speed_m_s": 1.0},
    ]
    assert step_rows_match_telemetry(ok, frames).predicates == {"step_rows_match_telemetry": True}
    result = step_rows_match_telemetry(shifted, frames)
    assert result.predicates == {"step_rows_match_telemetry": False}
    assert result.metrics["step_gap_max_error_m"] > 2.0
