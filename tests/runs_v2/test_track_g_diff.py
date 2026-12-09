"""The Track G diff against RA's template records (``scripts/stage3_track_g_diff.py``): matched by content, since a
GoalSpec compiled without a scene chooses its own ids."""

from __future__ import annotations

import json
import runpy

from scenelab.contracts.v2.goal import GoalSpec
from scenelab.paths import repo_root

DIFF = runpy.run_path(str(repo_root() / "scripts" / "stage3_track_g_diff.py"))
GOAL = GoalSpec.model_validate_json(
    (repo_root() / "catalogue/apartment_v1/reference/goal.json").read_bytes()
)
RECORD = {
    "id": "G-T-01",
    "set": "track_g",
    "family": "apartment_v1",
    "robot_id": "jackal",
    "robot_prefab": "jackal_ab_v1",
    "test_profile": "room/jackal",
    "motion_task": {"payload_required": True},
    "objects": [{"id": "cart", "asset": "cleaning_cart"}, {"id": "desk_9", "asset": "desk"}],
    "relations": [],
    "movers": [{"id": "cart"}],
    "route_proximity": {"subjects": [], "min_count": 2},
    "features": [{"id": "thr_9", "kind": "threshold"}],
    "lights": [
        {"id": "sun", "type": "sun", "azimuth_deg": 240, "elevation_deg": 30},
        {"id": "lamp_9", "type": "point"},
    ],
    "shadow": {"subject": "jackal", "camera": "room_fixed"},
}


def test_elements_match_by_content_and_differences_are_listed() -> None:
    r = DIFF["diff_one"](json.loads(json.dumps(RECORD)), GOAL)
    assert r["object_match"] == {"cart": "cart_01"}
    assert r["missing"] == {"objects": ["desk_9 (desk)"], "lights": ["lamp_9 (point)"]}
    assert set(r["extra"]) == {"relations"} and len(r["extra"]["relations"]) == 2
    assert r["param_differences"] == [
        "shadow camera: record room_fixed, compiled ['doorway_fixed']"
    ]
    assert r["sun_pose"]["azimuth_diff_deg"] == 10.0 and r["sun_pose"]["elevation_diff_deg"] == 0.0
    summary = DIFF["summarise"]({"G-T-01": r})
    assert summary["missing"] == 2 and summary["per_category"]["objects"]["missing_rate"] == 0.5
