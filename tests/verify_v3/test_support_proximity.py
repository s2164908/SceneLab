"""DEC-110: per-step "a foot is within the contact offset of a surface / of a deck's face" flags."""

from __future__ import annotations

import math

import pytest

from scenelab.verify_v3.support_proximity import (
    Box,
    FootCollider,
    box_gap,
    static_boxes,
    step_proximity,
)

IDENTITY = (0.0, 0.0, 0.0, 1.0)
OFFSET = 0.02


def _ground() -> Box:
    return Box(center=(0.0, -0.05, 0.0), half=(40.0, 0.05, 40.0), kind="support")


def _deck() -> Box:
    # a 1.2 m wide, 12 m long, 0.1 m thick deck with its top at y = 0.1, from z 17 to z 29
    return Box(center=(0.0, 0.05, 23.0), half=(0.6, 0.05, 6.0), kind="deck")


FOOT = FootCollider(offset=(0.0, -0.0375, 0.045), half=(0.095, 0.0375, 0.14))


def _gap(link: tuple[float, float, float], box: Box) -> float:
    return box_gap(FOOT, link, IDENTITY, box)


def test_a_foot_resting_on_the_ground_has_no_gap() -> None:
    # the link origin 0.075 m above the sole: the sole sits on y = 0
    assert _gap((0.0, 0.075, 0.0), _ground()) == pytest.approx(0.0, abs=1e-9)


def test_a_foot_above_the_ground_has_the_vertical_gap() -> None:
    assert _gap((0.0, 0.075 + 0.015, 0.0), _ground()) == pytest.approx(0.015, abs=1e-9)


def test_a_foot_beside_a_deck_has_the_horizontal_gap() -> None:
    # x extent of the foot is +-0.095 around the link: its +x face at link_x + 0.095
    link_x = -0.6 - 0.01 - 0.095  # 10 mm from the deck's -x face
    assert _gap((link_x, 0.075, 23.0), _deck()) == pytest.approx(0.01, abs=1e-9)


def test_far_boxes_have_a_large_gap() -> None:
    assert _gap((5.0, 0.075, 0.0), _deck()) > 4.0


def test_an_overlapping_foot_has_zero_gap() -> None:
    assert _gap((0.0, 0.05, 23.0), _deck()) == 0.0


def test_a_rotated_foot_uses_its_corners() -> None:
    # yawed 90 deg about y: the 0.28 m long axis lies along x
    s = math.sqrt(0.5)
    yaw90 = (0.0, s, 0.0, s)
    gap = box_gap(FOOT, (-0.6 - 0.01 - 0.185, 0.075, 23.0), yaw90, _deck())
    # the foot's +x extent after the yaw is its (offset z 0.045 + half z 0.14) = 0.185 forward
    assert gap == pytest.approx(0.01, abs=1e-6)


def _track(points: list[tuple[float, float, float, float]]) -> list[tuple[float, tuple, tuple]]:
    return [(t, (x, y, z), IDENTITY) for t, x, y, z in points]


def test_support_flags_follow_the_interpolated_gap() -> None:
    # a foot descending from 0.05 m to the ground between t = 0 and t = 0.02: the gap crosses the
    # contact offset (0.02 m) at t = 0.012; audit steps every 5 ms
    tracks = {"foot_l": _track([(0.0, 0.0, 0.075 + 0.05, 0.0), (0.02, 0.0, 0.075, 0.0)])}
    times = [0.0, 0.005, 0.010, 0.015, 0.020]
    flags = step_proximity(times, tracks, {"foot_l": FOOT}, [_ground()], OFFSET)
    assert flags.support == (False, False, False, True, True)


def test_steps_outside_the_track_get_no_flags() -> None:
    tracks = {"foot_l": _track([(1.0, 0.0, 0.075, 0.0), (1.02, 0.0, 0.075, 0.0)])}
    flags = step_proximity([0.0, 1.01, 2.0], tracks, {"foot_l": FOOT}, [_ground()], OFFSET)
    assert flags.support == (False, True, False)


def test_static_boxes_come_from_the_build_manifest() -> None:
    manifest = {
        "bodies": [
            {
                "id": "ground",
                "collection": "shell",
                "role": "support",
                "ground_pieces": [
                    {"centre_m": [0.0, -0.05, 0.0], "size_m": [20.0, 0.1, 58.0]},
                ],
            },
            {
                "id": "hazard_1",
                "collection": "hazards",
                "role": "bridge",
                "collider_type": "BoxCollider",
                "collider_size_m": [1.2, 0.1, 12.0],
                "initial_position": [0.0, 0.05, 23.0],
                "initial_yaw_deg": 0.0,
                "mass_kg": 0.0,
                "parts": [{"rotation_xyzw": [0, 0, 0, 1], "offset_m": [0, 0, 0]}],
            },
            {"id": "hazard_0", "collection": "hazards", "role": "water", "parts": []},
            {"id": "humanoid", "collection": "actors", "role": "robot", "parts": []},
        ]
    }
    boxes = static_boxes(manifest)
    kinds = sorted(box.kind for box in boxes)
    assert kinds == ["deck", "support"]
    deck = next(box for box in boxes if box.kind == "deck")
    assert deck.center == pytest.approx((0.0, 0.05, 23.0))
    assert deck.half == pytest.approx((0.6, 0.05, 6.0))
