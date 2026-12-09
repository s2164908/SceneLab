from __future__ import annotations

from pathlib import Path

from scenelab.verify_v3.joint import HELD_ERROR_LIMIT_CAP4_M, held_holder_offset
from scenelab.verify_v3.rotations import Rotations
from scenelab.verify_v3.telemetry import Telemetry


def _bundle(
    tmp_path: Path, *, holder_slip_m: float = 0.0, other_slip_m: float = 0.0
) -> tuple[Telemetry, Rotations, list]:
    """A box carried 1 m along z between hand_l (x = -0.1) and hand_r (x = +0.1)."""
    lines = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    rot = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    for frame in range(1, 101):
        t = round(frame * 0.02, 2)
        z = 0.5 * t  # carried at 0.5 m/s
        grown = min(max(t - 1.0, 0.0), 0.5) / 0.5  # the slip develops between t = 1.0 and 1.5
        rows = {
            ("humanoid", "hand_r"): (0.1, 1.0, z),
            ("humanoid", "hand_l"): (-0.1 - other_slip_m * 0.0, 1.0 + other_slip_m * grown, z),
            ("box", "body"): (0.0 + holder_slip_m * grown, 1.0, z),
        }
        for (actor, part), (x, y, zz) in rows.items():
            lines.append(
                f"{frame},{t},{actor},{part},dynamic_actor,{x},{y},{zz},0,0,0.5,0,0,0,active"
            )
            rot.append(f"{frame},{t},{actor},{part},0,0,0,1")
    (tmp_path / "actors.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (tmp_path / "rotations.csv").write_text("\n".join(rot) + "\n", encoding="utf-8")
    telemetry = Telemetry.parse(tmp_path / "actors.csv")
    return telemetry, Rotations.parse(tmp_path / "rotations.csv"), list(telemetry.by_actor["box"])


def _held(tmp_path: Path, part: str, **slips: float) -> float | None:
    telemetry, rotations, box = _bundle(tmp_path, **slips)
    return held_holder_offset(telemetry, box, part_id=part, start=0.5, end=2.0, rotations=rotations)


def test_a_rigidly_held_box_has_no_offset_change_in_the_holder_frame(tmp_path: Path) -> None:
    held = _held(tmp_path, "hand_r")
    assert held is not None and held < 1e-6


def test_a_25_mm_slip_in_the_holder_frame_fails_the_20_mm_limit(tmp_path: Path) -> None:
    held = _held(tmp_path, "hand_r", holder_slip_m=0.025)
    assert held is not None
    assert held > HELD_ERROR_LIMIT_CAP4_M


def test_a_110_mm_slip_of_the_non_holder_hand_does_not_touch_the_holder_measure(
    tmp_path: Path,
) -> None:
    # the box stays rigid on hand_r while hand_l drifts 110 mm: only the reported slip moves
    holder = _held(tmp_path, "hand_r", other_slip_m=0.11)
    non_holder = _held(tmp_path, "hand_l", other_slip_m=0.11)
    assert holder is not None and holder < 1e-6
    assert non_holder is not None and non_holder > 0.10


def test_no_rotations_means_no_frame_and_the_check_fails_closed(tmp_path: Path) -> None:
    telemetry, _rotations, box = _bundle(tmp_path)
    assert (
        held_holder_offset(telemetry, box, part_id="hand_r", start=0.5, end=2.0, rotations=None)
        is None
    )
