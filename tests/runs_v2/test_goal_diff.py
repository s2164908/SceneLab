"""E2's GoalSpec diff (``scripts/stage3_goal_diff.py``; 05 §8.4): which elements touch a defect and which pin its
control value, and whether a clean scene is a valid root under a GoalSpec."""

from __future__ import annotations

import json
import runpy

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root

REPO = repo_root()
DIFF = runpy.run_path(str(REPO / "scripts" / "stage3_goal_diff.py"))
GOAL_DOC = json.loads((REPO / "catalogue/apartment_v1/reference/goal.json").read_text())
GOAL = GoalSpec.model_validate(GOAL_DOC)
SCENE = SceneSpec.model_validate_json(
    (REPO / "catalogue/apartment_v1/reference/scene.json").read_bytes()
)
CAT = Catalogue.model_validate_json((REPO / "catalogue/apartment_v1/catalogue.json").read_bytes())


def test_a_feature_range_that_admits_the_control_and_refuses_the_defect_pins_it() -> None:
    touches = DIFF["defect_touches"](
        GOAL,
        {
            "pointer": "/shell/features/thr_living/height_m",
            "defect_value": 0.12,
            "control_value": 0.03,
        },
    )
    assert any(
        t["pins_control"] for t in touches if t["element"].startswith("protected_feature_ranges")
    )


def test_a_fixed_sun_pins_a_sun_attached_to_a_body_and_relations_are_not_matched_by_accident() -> (
    None
):
    touches = DIFF["defect_touches"](
        GOAL,
        {
            "pointer": "/lighting/sun/attach_to",
            "defect_value": "jackal_0",
            "control_value": "world",
        },
    )
    assert [t["element"] for t in touches if t["pins_control"]] == [
        "dynamic_requirements: light_fixed sun"
    ]
    assert not any(t["element"].startswith("relation") for t in touches)


def test_a_navigation_role_pins_only_when_the_defect_is_ignored() -> None:
    carving = DIFF["defect_touches"](
        GOAL,
        {
            "pointer": "/objects/cart_01/nav/role",
            "defect_value": "obstacle_static",
            "control_value": "obstacle_carving",
        },
    )
    assert carving and not any(t["pins_control"] for t in carving)
    ignored = DIFF["defect_touches"](
        GOAL,
        {
            "pointer": "/objects/cart_01/nav/role",
            "defect_value": "ignored",
            "control_value": "obstacle_static",
        },
    )
    assert any(t["pins_control"] for t in ignored)


def test_the_clean_scene_check_and_the_section_diff() -> None:
    assert DIFF["clean_scene_check"](GOAL, SCENE, CAT) == []
    moved = json.loads(json.dumps(GOAL_DOC))
    ob = next(o for o in moved["obligations"] if o["id"] == "OB-ROBOT")
    ob["params"]["start_region"] = {"min_x": 7.0, "min_z": 3.0, "max_x": 7.5, "max_z": 3.5}
    problems = DIFF["clean_scene_check"](GoalSpec.model_validate(moved), SCENE, CAT)
    assert problems and any("OB-ROBOT" in p or "validate_root" in p for p in problems)
    assert DIFF["section_diff"](GOAL_DOC, GOAL_DOC) == {}
    assert "obligations" in DIFF["section_diff"](moved, GOAL_DOC)
