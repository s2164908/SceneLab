"""A flailing humanoid link is not a teleport (lane E, 30 Oct, from the s31-c3 seed 33 fall).

The telemetry row of a part is the pose of its LINK ORIGIN (the joint) and the velocity of its
CENTRE OF MASS (``ArticulationBody.linearVelocity``).  For a link whose collider hangs below its
joint (the shin: 0.175 m, the forearm: 0.13 m, the foot: 0.059 m) the two points move differently
once the link spins: the origin moves by an extra ``omega x r``.  A shin at 22 rad/s in a fall moves
its knee 0.18 m in one 20 ms frame while the centre-of-mass velocity accounts for 0.13 m, and the
continuity test used to reject the whole bundle as unparseable evidence instead of a clean FELL.
The test now adds the rotational term ``|omega| * r_link`` to the speed that must explain the
displacement; a link whose origin is its centre of mass gets no allowance.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

import pytest

from scenelab.verify_v3.telemetry import LINK_COM_OFFSET_M, Telemetry, TelemetryError

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"

# s31-c3-s33 humanoid/shin_r, frames 970-976 (t = 17.34 .. 17.46): pose, COM velocity, angular velocity.
S33_SHIN = [
    (
        970,
        17.34,
        (1.853027, 0.589623, 12.93011),
        (2.39408, 0.782462, -0.23327),
        (-4.352535, 4.013775, -10.13459),
    ),
    (
        971,
        17.36,
        (1.961543, 0.620274, 12.92353),
        (3.947692, -1.206047, -1.339006),
        (-3.418271, 9.582155, -14.59897),
    ),
    (
        972,
        17.38,
        (2.109427, 0.58664, 12.88171),
        (3.205736, -4.410822, -3.370798),
        (-2.359556, 14.28467, -18.79714),
    ),
    (
        973,
        17.4,
        (2.22072, 0.476152, 12.79369),
        (-0.701646, -5.27854, -3.608957),
        (-1.360178, 13.58528, -17.22578),
    ),
    (
        974,
        17.42,
        (2.246, 0.373407, 12.72325),
        (-1.814334, -3.39377, -1.817697),
        (-1.062992, 8.369689, -11.12137),
    ),
    (
        975,
        17.44,
        (2.246823, 0.348162, 12.71486),
        (0.694977, -0.231352, -0.047602),
        (2.216464, -2.547046, 3.827099),
    ),
    (
        976,
        17.46,
        (2.248893, 0.345194, 12.72468),
        (0.253053, -0.162465, 0.028955),
        (2.686018, -0.613354, 0.77209),
    ),
]


def _write(path: Path, part: str, rows: list[tuple[Any, ...]]) -> Path:
    lines = [HEADER]
    for frame, t, pose, velocity, angular in rows:
        values = ",".join(str(v) for v in (*pose, *velocity, *angular))
        lines.append(f"{frame},{t},humanoid,{part},dynamic_actor,{values},active")
    target = path / "actors.csv"
    target.write_text("\n".join(lines) + "\n")
    return target


def test_a_flailing_shin_whose_origin_outruns_its_com_velocity_parses(tmp_path: Path) -> None:
    # the 17.38 -> 17.40 step moves the knee 0.18 m (9 m/s) at a COM speed of 6.5 m/s and 22 rad/s
    Telemetry.parse(_write(tmp_path, "shin_r", S33_SHIN))


@pytest.mark.parametrize(
    "part", ["pelvis", "thigh_r", "torso", "head", "upper_arm_l", "hand_r", "wheel"]
)
def test_a_link_whose_origin_is_its_centre_of_mass_gets_no_allowance(
    tmp_path: Path, part: str
) -> None:
    with pytest.raises(TelemetryError, match="non-continuous pose"):
        Telemetry.parse(_write(tmp_path, part, S33_SHIN))


def _jump(part: str, jump_m: float, omega: float = 0.0) -> list[tuple[Any, ...]]:
    rows = []
    for k in range(1, 12):
        x = 1.0 + (jump_m if k >= 6 else 0.0)
        rows.append((k, round(0.02 * k, 2), (x, 0.5, 2.0), (0.0, 0.0, 0.0), (0.0, 0.0, omega)))
    return rows


@pytest.mark.parametrize("part", ["shin_r", "forearm_l", "foot_r"])
def test_a_forged_jump_of_a_rotating_link_still_fails(tmp_path: Path, part: str) -> None:
    # at the fastest honest spin (43 rad/s) the allowance is 0.15 m for the shin; 0.35 m is a teleport
    with pytest.raises(TelemetryError, match="non-continuous pose"):
        Telemetry.parse(_write(tmp_path, part, _jump(part, 0.35, omega=43.0)))


@pytest.mark.parametrize("part", ["shin_r", "forearm_l", "foot_r", "pelvis"])
def test_a_forged_jump_of_a_resting_link_fails(tmp_path: Path, part: str) -> None:
    with pytest.raises(TelemetryError, match="non-continuous pose"):
        Telemetry.parse(_write(tmp_path, part, _jump(part, 0.18)))


def test_the_allowance_is_the_distance_from_the_origin_to_the_centre_of_mass() -> None:
    # PhysHumanoidV3.Link: shin box centre (0, -0.175, 0), forearm capsule centre (0, -0.13, 0),
    # foot box centre (0, -0.0375, 0.045); every other link is centred on its origin.
    assert {
        "shin": pytest.approx(0.175),
        "forearm": pytest.approx(0.13),
        "foot": pytest.approx(math.hypot(0.0375, 0.045)),
    } == LINK_COM_OFFSET_M


S33 = Path("/data/scenelab-tmp/lane-a/stage31-prerc0-dryrun-r1-C/s31-c3-s33/telemetry/actors.csv")


@pytest.mark.skipif(not S33.exists(), reason="lane A's pre-RC0 bundle is absent")
def test_the_real_s33_bytes_parse(tmp_path: Path) -> None:
    assert len(Telemetry.parse(S33).samples) > 0


@pytest.mark.skipif(not S33.exists(), reason="lane A's pre-RC0 bundle is absent")
def test_a_forged_copy_of_the_real_s33_bytes_fails(tmp_path: Path) -> None:
    with S33.open() as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        names = reader.fieldnames
    assert names is not None
    moved = 0
    for row in rows:
        if row["part_id"] == "shin_r" and row["frame"] == "960":
            row["pose_x"] = str(float(row["pose_x"]) + 0.4)
            moved += 1
    assert moved == 1
    forged = tmp_path / "actors.csv"
    with forged.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=names)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(TelemetryError, match="non-continuous pose"):
        Telemetry.parse(forged)
