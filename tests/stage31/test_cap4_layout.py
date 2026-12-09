"""The cap-4 declaration is reachable from one stance (plan section 2: no locomotion).

The humanoid's shoulder midpoint is 1.355 m high; a 0.30 m box held by both hands must have its centre
within 0.50 m of it, at least 0.38 m ahead of the stance axis and at most 0.30 m to either side.  With the
two points a horizontal distance ``s`` apart the best stance faces their midpoint from ``f = 0.38`` m.
Lane A's typed check in ``contracts/v3/grammar.py`` states the same rule; this test pins the layout to it.
"""

from __future__ import annotations

import math
from typing import Any

from scenelab.stage31.scene_factory import build_scene

SHOULDER_HEIGHT_M = 1.355
BOX_REACH_M = 0.50
MIN_FORWARD_M = 0.38
MAX_LATERAL_M = 0.30


def _body(scene: dict[str, Any], body_id: str) -> dict[str, Any]:
    return next(row for row in scene["bodies"] if row["body_id"] == body_id)


def _position(body: dict[str, Any]) -> tuple[float, float, float]:
    pose = body["pose"]["position"]
    return pose["x"], pose["y"], pose["z"]


def test_one_stance_reaches_the_pick_and_the_place_point() -> None:
    scene = build_scene(4, task_id="s31-c4")
    pick = _position(_body(scene, "pick_box"))
    table = _body(scene, "table")
    table_x, table_y, table_z = _position(table)
    top = table_y + table["colliders"][0]["size_m"][1] / 2
    place = (table_x, top + _body(scene, "pick_box")["colliders"][0]["size_m"][1] / 2, table_z)
    separation = math.hypot(pick[0] - place[0], pick[2] - place[2])
    assert separation / 2 <= MAX_LATERAL_M
    for point in (pick, place):
        dy = SHOULDER_HEIGHT_M - point[1]
        distance = math.sqrt(MIN_FORWARD_M**2 + (separation / 2) ** 2 + dy**2)
        assert distance <= BOX_REACH_M, (point, distance)


def test_the_humanoid_stands_where_the_stance_assumes() -> None:
    scene = build_scene(4, task_id="s31-c4")
    humanoid = _position(_body(scene, "humanoid"))
    pick = _position(_body(scene, "pick_box"))
    place_x = _position(_body(scene, "table"))[0]
    # The box centres are ahead of the humanoid (+z) and symmetric about its axis.
    assert pick[2] - humanoid[2] >= MIN_FORWARD_M - 1e-9
    assert abs((pick[0] - humanoid[0]) + (place_x - humanoid[0])) < 1e-9
    assert humanoid[1] + 0.22 + 0.26 == SHOULDER_HEIGHT_M


def test_the_supports_start_clear_of_the_toes() -> None:
    """The humanoid spawns with its toes 0.185 m ahead of the pelvis; furniture must not overlap them."""
    scene = build_scene(4, task_id="s31-c4")
    humanoid_z = _position(_body(scene, "humanoid"))[2]
    for body_id in ("shelf", "table"):
        body = _body(scene, body_id)
        near_face = body["pose"]["position"]["z"] - body["colliders"][0]["size_m"][2] / 2
        assert near_face >= humanoid_z + 0.185 + 0.01, body_id
