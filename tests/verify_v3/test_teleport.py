"""X7: no_teleport is a measurement, not a constant."""

from __future__ import annotations

from pathlib import Path

from scenelab.verify_v3.predicates import PredicateInputs, _body_rows, _teleports
from scenelab.verify_v3.telemetry import Telemetry

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"


def _telemetry(tmp: Path, *, pad_step_m: float, jump_at: int | None = None, jump_m: float = 0.0):
    lines = [HEADER]
    x = 0.0
    for k in range(1, 101):
        if jump_at is not None and k == jump_at:
            x += jump_m
        else:
            x += pad_step_m
        speed = (jump_m if jump_at is not None and abs(k - jump_at) <= 1 else pad_step_m) / 0.02
        t = round(k * 0.02, 2)
        lines.append(f"{k},{t},jackal_arm_v1,left_pad,robot,{x},0.9,2,{speed},0,0,0,0,0,active")
        lines.append(f"{k},{t},pick_box,body,dynamic_actor,0.5,0.9,2,0,0,0,0,0,0,active")
    path = tmp / "actors.csv"
    path.write_text("\n".join(lines) + "\n")
    return Telemetry.parse(path)


def _teleports_of(telemetry: Telemetry):
    inputs = PredicateInputs(task_id="t", capability=2, truth={}, metrics={}, telemetry=telemetry)
    return _teleports(inputs, _body_rows(telemetry, "pick_box"))


def test_an_honest_arm_swing_at_3_m_s_is_not_a_teleport(tmp_path: Path) -> None:
    assert _teleports_of(_telemetry(tmp_path, pad_step_m=0.06)) == []


def test_a_jump_with_a_matching_claimed_velocity_is_still_a_teleport(tmp_path: Path) -> None:
    # 0.3 m in one frame with velocity 15 m/s on both sides: the telemetry parser's continuity
    # test lets it through (position and velocity agree); the plausible-speed bound does not.
    jumps = _teleports_of(_telemetry(tmp_path, pad_step_m=0.0, jump_at=50, jump_m=0.3))
    assert [name for name, _, _ in jumps] == ["jackal_arm_v1.left_pad"]
    assert jumps[0][2] > 0.29


def test_the_object_is_checked_too(tmp_path: Path) -> None:
    lines = [HEADER]
    for k in range(1, 61):
        x = 0.5 if k < 30 else 0.9
        t = round(k * 0.02, 2)
        lines.append(f"{k},{t},pick_box,body,dynamic_actor,{x},0.9,2,20,0,0,0,0,0,active")
    path = tmp_path / "actors.csv"
    path.write_text("\n".join(lines) + "\n")
    telemetry = Telemetry.parse(path)
    jumps = _teleports_of(telemetry)
    assert [name for name, _, _ in jumps] == ["pick_box.body"]
