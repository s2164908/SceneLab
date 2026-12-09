from __future__ import annotations

from typing import Any

from scenelab.verify_v3.predicates import _placement_error

COUNTER: dict[str, Any] = {
    "body_id": "counter",
    "pose": {"position": {"x": 0.43, "y": 0.04, "z": -0.12}, "yaw_deg": 0.0},
    "colliders": [{"kind": "box", "size_m": [0.25, 0.08, 0.4]}],
}
BOX: dict[str, Any] = {
    "body_id": "pick_box",
    "pose": {"position": {"x": -0.38, "y": 0.14, "z": -0.12}, "yaw_deg": 0.0},
    "colliders": [{"kind": "box", "size_m": [0.12, 0.12, 0.12]}],
}


def test_a_box_resting_on_the_marked_point_is_at_it() -> None:
    # The plan: "at means within 0.10 m of the point", the marked point on the counter.  A 0.12 m
    # box resting on the 0.08 m counter has its centre 0.10 m above the counter's centre, so
    # measuring from the body centre made every honest placement 0.10 m off (s31-d2-2).
    resting = (0.419, 0.14, -0.1208)
    assert _placement_error("at", resting, BOX, COUNTER) < 0.02


def test_a_box_on_the_counter_but_far_from_the_point_is_not_at_it() -> None:
    assert _placement_error("at", (0.43, 0.14, 0.07), BOX, COUNTER) > 0.10


def test_a_box_hovering_above_the_point_is_not_at_it() -> None:
    assert _placement_error("at", (0.43, 0.30, -0.12), BOX, COUNTER) > 0.10
