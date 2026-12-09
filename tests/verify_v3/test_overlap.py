"""Geometric overlap of the car and the protected actor (plan section 2, "zero contact")."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from scenelab.verify_v3.overlap import (
    Box,
    Capsule,
    manifest_parts,
    protected_overlap,
    separation,
)
from scenelab.verify_v3.rotations import Rotations
from scenelab.verify_v3.telemetry import Telemetry

IDENTITY = (0.0, 0.0, 0.0, 1.0)
AXES = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _box(centre: tuple[float, float, float], half: tuple[float, float, float]) -> Box:
    return Box(centre, AXES, half)


def test_boxes_apart_touching_and_overlapping() -> None:
    first = _box((0, 0, 0), (1, 1, 1))
    assert separation(first, _box((3, 0, 0), (1, 1, 1))) == pytest.approx(1.0)
    assert separation(first, _box((2, 0, 0), (1, 1, 1))) == pytest.approx(0.0)
    assert separation(first, _box((1.5, 0, 0), (1, 1, 1))) < 0.0


def test_a_rotated_box_is_tested_in_its_own_axes() -> None:
    c, s = math.cos(math.radians(45)), math.sin(math.radians(45))
    turned = Box((2.2, 0, 0), ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)), (1, 1, 1))
    # the corner of the turned box reaches 1 + sqrt(2) - ... along x: still apart by SAT
    assert separation(_box((0, 0, 0), (1, 1, 1)), turned) < 0.0


def test_capsule_against_box_and_capsule() -> None:
    pedestrian = Capsule((3.0, 0.2, 0.0), (3.0, 1.5, 0.0), 0.2)
    car = _box((0, 0.7, 0), (0.9, 0.5, 2.1))
    assert separation(pedestrian, car) == pytest.approx(3.0 - 0.9 - 0.2)
    assert separation(Capsule((0.7, 0.2, 0.0), (0.7, 1.5, 0.0), 0.2), car) < 0.0  # overlaps
    other = Capsule((3.5, 0.2, 0.0), (3.5, 1.5, 0.0), 0.2)
    assert separation(pedestrian, other) == pytest.approx(0.1)
    sphere = Capsule((0.0, 5.0, 0.0), (0.0, 5.0, 0.0), 0.5)
    assert separation(sphere, car) == pytest.approx(5.0 - 1.2 - 0.5)


def _manifest(*, car_parts: object = "default", pedestrian_parts: object = "default") -> dict:
    car = [
        {
            "part_id": "chassis",
            "collider_type": "BoxCollider",
            "size_m": [1.8, 1.4, 4.2],
            "offset_m": [0.0, 0.0, 0.0],
            "rotation_xyzw": [0.0, 0.0, 0.0, 1.0],
            "provides_contacts": True,
        }
    ]
    pedestrian = [
        {
            "part_id": "pelvis",
            "collider_type": "CapsuleCollider",
            "radius_m": 0.225,
            "height_m": 1.75,
            "axis": 1,
            "offset_m": [0.0, 0.0, 0.0],
            "rotation_xyzw": [0.0, 0.0, 0.0, 1.0],
            "provides_contacts": True,
        }
    ]
    return {
        "bodies": [
            {"id": "car", "parts": car if car_parts == "default" else car_parts},
            {
                "id": "pedestrian",
                "parts": pedestrian if pedestrian_parts == "default" else pedestrian_parts,
            },
        ]
    }


def _bundle(tmp_path: Path, *, pedestrian_x: float, stops_at: float) -> tuple[Telemetry, Rotations]:
    """The car drives at 10 m/s from z = 0 and stops with its centre at ``stops_at``."""
    directory = tmp_path / "telemetry"
    directory.mkdir(exist_ok=True)
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    turns = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    z = 0.0
    for frame in range(1, 301):
        t = -1.0 + frame * 0.02
        step = min(0.2, max(0.0, stops_at - z))
        speed = step / 0.02
        z += step
        rows.append(
            f"{frame},{t:.2f},car,chassis,vehicle,0,0.7,{z:.6f},0,0,{speed:.6f},0,0,0,active"
        )
        rows.append(
            f"{frame},{t:.2f},pedestrian,pelvis,actor,{pedestrian_x},0.875,50,0,0,0,0,0,0,active"
        )
        turns.append(f"{frame},{t:.2f},car,chassis,0,0,0,1")
        turns.append(f"{frame},{t:.2f},pedestrian,pelvis,0,0,0,1")
    (directory / "actors.csv").write_text("\n".join(rows) + "\n")
    (directory / "rotations.csv").write_text("\n".join(turns) + "\n")
    return Telemetry.parse(directory / "actors.csv"), Rotations.parse(directory / "rotations.csv")


def _run(tmp_path: Path, manifest: dict | None, *, pedestrian_x: float = 0.0, stops_at: float):
    telemetry, rotations = _bundle(tmp_path, pedestrian_x=pedestrian_x, stops_at=stops_at)
    return protected_overlap(
        telemetry,
        rotations,
        manifest,
        car_id="car",
        protected_ids=["pedestrian"],
        margin_m=0.001,
    )


def test_a_car_that_stops_short_never_overlaps(tmp_path: Path) -> None:
    result = _run(tmp_path, _manifest(), stops_at=40.0)  # front at 42.1, pedestrian rear at ~49.0
    assert result.passed
    assert result.failures == []
    assert result.frames_checked == 300
    assert result.min_separation_m is not None and result.min_separation_m > 6.0
    assert result.all_provide_contacts


def test_a_car_that_reaches_the_pedestrian_overlaps(tmp_path: Path) -> None:
    result = _run(tmp_path, _manifest(), stops_at=48.5)  # front at 50.6, inside the capsule
    assert not result.passed
    assert result.overlapping_frames > 0
    assert result.min_separation_m is not None and result.min_separation_m < 0.0


def test_a_pedestrian_on_the_sidewalk_is_never_overlapped(tmp_path: Path) -> None:
    result = _run(tmp_path, _manifest(), pedestrian_x=5.0, stops_at=60.0)
    assert result.passed


def test_the_margin_counts_a_touching_pair(tmp_path: Path) -> None:
    # The car's front is at z + 2.1 and the upright capsule's rear at 50 - 0.225 = 49.775
    # (a 1.75 m capsule on the x axis of the car: radius 0.225).  Stop 0.5 mm short: inside the 1 mm margin.
    near = _run(tmp_path, _manifest(), stops_at=49.775 - 2.1 - 0.0005)
    assert not near.passed and near.overlapping_frames > 0
    # Stop 5 mm short: clear of the margin.
    clear = _run(tmp_path, _manifest(), stops_at=49.775 - 2.1 - 0.005)
    assert clear.passed


@pytest.mark.parametrize(
    "manifest",
    [
        None,
        {"bodies": []},
        _manifest(car_parts=[]),
        _manifest(pedestrian_parts=None),
        _manifest(
            pedestrian_parts=[
                {
                    "part_id": "pelvis",
                    "collider_type": "MeshCollider",
                    "offset_m": [0, 0, 0],
                    "rotation_xyzw": [0, 0, 0, 1],
                    "provides_contacts": True,
                }
            ]
        ),
        _manifest(
            car_parts=[
                {"part_id": "chassis", "collider_type": "BoxCollider", "size_m": [1.8, 1.4, 4.2]}
            ]
        ),
    ],
)
def test_missing_or_unusable_geometry_fails_closed(tmp_path: Path, manifest: dict | None) -> None:
    result = _run(tmp_path, manifest, stops_at=40.0)
    assert not result.passed
    assert result.failures


def test_no_rotations_fails_closed(tmp_path: Path) -> None:
    telemetry, _ = _bundle(tmp_path, pedestrian_x=0.0, stops_at=40.0)
    result = protected_overlap(
        telemetry, None, _manifest(), car_id="car", protected_ids=["pedestrian"], margin_m=0.001
    )
    assert not result.passed and result.failures == ["no_rotations"]


def test_a_collider_without_contacts_is_reported(tmp_path: Path) -> None:
    manifest = _manifest()
    manifest["bodies"][1]["parts"][0]["provides_contacts"] = False
    result = _run(tmp_path, manifest, stops_at=40.0)
    assert result.passed  # geometry is fine
    assert not result.all_provide_contacts


def test_manifest_parts_reads_the_built_dimensions() -> None:
    parts, failures = manifest_parts(_manifest(), "pedestrian")
    assert failures == []
    assert parts[0].kind == "CapsuleCollider" and parts[0].height == pytest.approx(1.75)


def test_an_overlap_in_the_pre_roll_is_found(tmp_path: Path) -> None:
    """The car starts inside the pedestrian's capsule and drives away at t = 0."""
    directory = tmp_path / "telemetry"
    directory.mkdir()
    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"]
    turns = ["frame,t,actor_id,part_id,qx,qy,qz,qw"]
    z = 0.0
    for frame in range(1, 301):
        t = round(-1.0 + frame * 0.02, 2)
        speed = 10.0 if t > 0 else 0.0
        z += speed * 0.02
        rows.append(f"{frame},{t:.2f},car,chassis,vehicle,0,0.7,{z:.6f},0,0,{speed},0,0,0,active")
        rows.append(f"{frame},{t:.2f},pedestrian,pelvis,actor,0,0.875,0,0,0,0,0,0,0,active")
        turns.append(f"{frame},{t:.2f},car,chassis,0,0,0,1")
        turns.append(f"{frame},{t:.2f},pedestrian,pelvis,0,0,0,1")
    (directory / "actors.csv").write_text("\n".join(rows) + "\n")
    (directory / "rotations.csv").write_text("\n".join(turns) + "\n")
    result = protected_overlap(
        Telemetry.parse(directory / "actors.csv"),
        Rotations.parse(directory / "rotations.csv"),
        _manifest(),
        car_id="car",
        protected_ids=["pedestrian"],
        margin_m=0.001,
    )
    # the 50 pre-roll frames (t = -0.98 .. 0.00) plus the frames while the car clears the capsule
    assert result.overlapping_frames >= 50
    assert not result.passed


def _random_box(rng, centre_scale: float):
    import random as _random  # noqa: F401

    def unit(v):
        n = math.sqrt(sum(c * c for c in v))
        return tuple(c / n for c in v)

    a = unit((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
    helper = (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0)
    b = unit(
        (
            a[1] * helper[2] - a[2] * helper[1],
            a[2] * helper[0] - a[0] * helper[2],
            a[0] * helper[1] - a[1] * helper[0],
        )
    )
    c = (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )
    centre = tuple(rng.uniform(-centre_scale, centre_scale) for _ in range(3))
    half = tuple(rng.uniform(0.2, 1.0) for _ in range(3))
    return Box(centre, (a, b, c), half)


def _surface_points(box: Box, n: int = 9):
    points = []
    for i in range(n):
        for j in range(n):
            u = -1.0 + 2.0 * i / (n - 1)
            v = -1.0 + 2.0 * j / (n - 1)
            for axis in range(3):
                other = [(axis + 1) % 3, (axis + 2) % 3]
                for sign in (-1.0, 1.0):
                    local = [0.0, 0.0, 0.0]
                    local[axis] = sign
                    local[other[0]] = u
                    local[other[1]] = v
                    points.append(
                        tuple(
                            box.centre[k]
                            + sum(local[m] * box.half[m] * box.axes[m][k] for m in range(3))
                            for k in range(3)
                        )
                    )
    return points


def test_the_box_separation_is_a_lower_bound_of_the_true_gap() -> None:
    """Random rotated boxes: SAT never reports more room than there is (so it errs toward overlap),
    and boxes that really overlap are reported as overlapping."""
    import random

    from scenelab.verify_v3.overlap import _point_box_distance

    rng = random.Random(20261029)
    overlapping = 0
    for _ in range(300):
        first, second = _random_box(rng, 1.6), _random_box(rng, 1.6)
        bound = separation(first, second)
        sampled = min(_point_box_distance(p, second) for p in _surface_points(first))
        # the sampled minimum over A's surface is an upper bound of the true gap, so the SAT value,
        # a lower bound of the true gap, can never exceed it
        assert bound <= sampled + 1e-9
        if sampled == 0.0:  # a surface point of A lies inside B: they overlap
            overlapping += 1
            assert bound <= 0.0
    assert overlapping > 20  # the sample really contains overlaps
