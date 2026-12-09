"""The dynamic half of Track R's acceptance (``scripts/stage3_clean_task_check.py``): a mover that never meets the
route fails OB-MOVE along the spec route, one that crosses it holds, and the bound boxes are placed in their rooms."""

from __future__ import annotations

import json
import runpy

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root
from scenelab.runs_v2.goal_compiler import bind_track_r

REPO = repo_root()
CHECK = runpy.run_path(str(REPO / "scripts" / "stage3_clean_task_check.py"))
SCENE = SceneSpec.model_validate_json(
    (REPO / "catalogue/apartment_v1/reference/scene.json").read_bytes()
)
CAT = Catalogue.model_validate_json((REPO / "catalogue/apartment_v1/catalogue.json").read_bytes())


def test_a_mover_away_from_the_route_fails_and_one_across_it_holds() -> None:
    doc = json.loads((REPO / "catalogue/apartment_v1/reference/goal.json").read_text())
    for ob in doc["obligations"]:
        if ob["id"] == "OB-MOVE":
            ob["subject_ids"] = ["cart_01", "door_store_leaf"]
    goal, _ = bind_track_r(GoalSpec.model_validate(doc), SCENE)
    route = {r["subject"]: r["ok"] for r in CHECK["route_obligations"](goal, SCENE, CAT)}
    assert route == {"cart_01": True, "door_store_leaf": False}
    robot = goal.robot_obligation().params
    assert CHECK["region_room"](SCENE, robot.start_region)["room"] == "hall"
    assert CHECK["region_room"](SCENE, robot.goal_region)["room"] == "living"
