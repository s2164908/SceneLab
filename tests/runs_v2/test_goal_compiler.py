"""The v2 goal compiler (``runs_v2.goal_compiler``; 03 §6.1): the entity index's allow-list, the strict parse, the
one retry with the error sent back, the loud failure and the compile record, with a scripted model."""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Any

import pytest

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.paths import repo_root
from scenelab.runs_v2.goal_compiler import (
    ENTITY_INDEX_FIELDS,
    GoalCompileError,
    GoalCompiler,
    entity_index,
)
from scenelab.runs_v2.ma_roles import RoleCall, load_prompt
from scenelab.runs_v2.scheduler import Cost

REPO = repo_root()
SCENE = json.loads((REPO / "catalogue/apartment_v1/reference/scene.json").read_text())
GOAL = json.loads((REPO / "catalogue/apartment_v1/reference/goal.json").read_text())
YARD = json.loads((REPO / "catalogue/street_yard_v1/reference/scene.json").read_text())
CAT = Catalogue.model_validate_json((REPO / "catalogue/apartment_v1/catalogue.json").read_bytes())
PROMPT = "The Jackal carries a parcel from the hall into the living room."


def _reply(**over: Any) -> str:
    # the reference GoalSpec's two `on` relations are not in PROMPT, so a reply to it states none
    doc = {k: v for k, v in GOAL.items() if k not in ("goal_id", "prompt_sha256")} | {
        "relations": []
    }
    return json.dumps({**doc, **over})


class Scripted:
    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: list[RoleCall] = []

    def __call__(self, call: RoleCall) -> tuple[str, Cost]:
        self.calls.append(call)
        return self.replies.pop(0), Cost(
            calls=1, usd=Decimal("0.004"), input_tokens=9000, output_tokens=3000
        )


def _texts(call: RoleCall) -> str:
    return " ".join(b["text"] for b in call.blocks if b["type"] == "text")


def test_the_entity_index_keeps_only_the_allow_listed_fields() -> None:
    """Ids, asset ids, prefabs and floor polygons only: no width, height, pose, physics, navigation role, motion,
    light value or parameter of the scene reaches the compiler, so no defect's control value can."""
    doc = json.loads(json.dumps(SCENE))
    doc["shell"]["openings"]["door_living"]["width_m"] = 0.777
    doc["shell"]["features"]["thr_living"]["height_m"] = 0.0333
    doc["objects"]["cart_01"]["nav"]["role"] = "obstacle_static"
    doc["objects"]["cart_01"]["transform"]["position"]["x"] = 6.789
    doc["robots"]["jackal_0"]["params"]["wheel_friction"] = 0.123
    doc["robots"]["jackal_0"]["max_speed_m_s"] = 0.765
    doc["lighting"]["sun"]["azimuth_deg"] = 123.4
    doc["lighting"]["sun"]["attach_to"] = "jackal_0"
    index = entity_index(doc)
    assert set(index) <= set(ENTITY_INDEX_FIELDS)
    assert all(set(v) == {"asset_id"} for v in index["objects"].values())
    assert all(set(v) == {"prefab_id"} for v in index["robots"].values())
    assert all(set(v) == {"floor_polygon"} for v in index["rooms"].values())
    for key in ("openings", "features", "lights", "zones", "motifs"):
        assert all(isinstance(x, str) for x in index[key]), key
    text = json.dumps(index)
    for leaked in (
        "0.777",
        "0.0333",
        "obstacle_static",
        "6.789",
        "0.123",
        "0.765",
        "123.4",
        "attach_to",
        "width_m",
        "height_m",
        "transform",
        "nav",
        "motion",
        "intensity",
        "payload",
        "waypoints",
        "spawn",
        "keyframes",
    ):
        assert leaked not in text, leaked
    assert "door_living" in index["openings"] and "thr_living" in index["features"]
    assert index["objects"]["cart_01"] == {"asset_id": "cleaning_cart"} and "sun" in index["lights"]
    # a yard has no rooms: its floor is its ground slab
    yard = entity_index(YARD)
    assert "rooms" not in yard and yard["ground"]["floor_polygon"][2] == {"x": 16.0, "z": 24.0}


def test_a_valid_reply_compiles_with_the_systems_fields_and_is_recorded() -> None:
    reply = _reply()
    model = Scripted(reply)
    gid = uuid.uuid4()
    result = GoalCompiler(model, CAT).compile(
        PROMPT, family="apartment_v1", scene=SCENE, goal_id=gid, label="t1"
    )
    assert result.goal.goal_id == gid and result.goal.prompt_sha256 == sha256_hex(PROMPT.encode())
    rec = result.record
    assert rec["role_prompt_sha256"] == load_prompt("goal_compiler")[1]
    assert rec["model_id"] == "claude-haiku-5-5" and rec["status"].startswith("DRAFT")
    assert len(rec["attempts"]) == 1 and rec["attempts"][0]["raw"] == reply
    assert (rec["usd"], rec["input_tokens"], rec["output_tokens"]) == ("0.004", 9000, 3000)
    call = model.calls[0]
    assert call.role == "goal_compiler" and call.max_output_tokens == 16384
    assert (
        "JSON schema of the reply" in call.system
        and '"goal_id"' not in call.system.split("JSON schema of the reply")[1]
    )
    text = _texts(call)
    assert '"task_prompt"' in text and '"entity_index"' in text and '"conventions"' in text
    assert "0.777" not in text and '"width_m"' not in text  # the scene's values never reach it


def test_an_invalid_reply_gets_one_retry_that_sends_the_error_back() -> None:
    bad = _reply(protected_ids=[*GOAL["protected_ids"], "no_such_cart"])
    model = Scripted(bad, _reply())
    compiler = GoalCompiler(model, CAT)
    result = compiler.compile(PROMPT, family="apartment_v1", scene=SCENE)
    assert len(model.calls) == 2 and "no_such_cart" in _texts(model.calls[1])
    assert "previous_reply_error" in _texts(model.calls[1])
    assert [a["error"] is None for a in result.record["attempts"]] == [False, True]
    assert result.record["usd"] == "0.008"


def test_two_invalid_replies_fail_loudly() -> None:
    model = Scripted("not json", _reply(test_profile="yard/jackal"))
    compiler = GoalCompiler(model, CAT)
    with pytest.raises(GoalCompileError, match="two invalid replies"):
        compiler.compile(PROMPT, family="apartment_v1", scene=SCENE, label="t2")
    assert len(model.calls) == 2 and len(compiler.attempts) == 2
    failed = compiler.failed_record("t2", PROMPT, SCENE)
    assert failed["goal"] is None and all(a["error"] for a in failed["attempts"])


@pytest.mark.parametrize(
    "raw",
    [
        '{"family": "apartment_v1", "family": "apartment_v1"}',  # a duplicate key, even an identical one
        '{"family": NaN}',
        "[1, 2]",
    ],
)
def test_the_parse_is_strict(raw: str) -> None:
    model = Scripted(raw, raw)
    with pytest.raises(GoalCompileError):
        GoalCompiler(model, CAT).compile(PROMPT, family="apartment_v1", scene=SCENE)


def test_the_family_is_the_tasks() -> None:
    model = Scripted(_reply(family="street_yard_v1"), _reply(family="street_yard_v1"))
    with pytest.raises(GoalCompileError, match="family"):
        GoalCompiler(model, CAT).compile(PROMPT, family="apartment_v1", scene=SCENE)
    with pytest.raises(ValueError, match="the scene is"):
        GoalCompiler(Scripted(_reply()), CAT).compile(PROMPT, family="street_yard_v1", scene=SCENE)


def test_without_an_entity_index_any_ids_are_accepted() -> None:
    """Track G: there is no scene yet, so the compiler chooses the ids the planners will use."""
    model = Scripted(_reply())
    result = GoalCompiler(model, CAT).compile(PROMPT, family="apartment_v1")
    assert result.record["entity_index"] is None and '"entity_index"' not in _texts(model.calls[0])


def test_the_track_r_binding_copies_light_poses_and_builds_the_regions_by_rule() -> None:
    """Track R's binding (option (B), 23 Oct): OB-LIGHT's poses come from the clean scene by id, OB-ROBOT's regions are
    the fixed boxes round the clean spawn and goal (the goal's half-size DM3's arrival radius); every bound field is
    recorded; and the clean scene is then a valid root under the GoalSpec."""
    from scenelab.contracts.v2.goal import GoalSpec
    from scenelab.runs_v2.goal_compiler import GOAL_REGION_HALF_M, START_REGION_HALF_M, bind_track_r

    doc = json.loads(json.dumps(GOAL))
    for ob in doc["obligations"]:
        if ob["id"] == "OB-LIGHT":
            ob["params"]["sun"] = {"azimuth_deg": 270.0, "elevation_deg": 15.0}
            ob["subject_ids"] = sorted({*ob["subject_ids"], "lamp_living"})
            ob["params"]["light_poses"] = {
                "lamp_living": {
                    "position": {"x": 0.0, "y": 2.0, "z": 0.0},
                    "yaw_deg": 0.0,
                    "pitch_deg": 45.0,
                    "roll_deg": 0.0,
                }
            }
        if ob["id"] == "OB-ROBOT":
            ob["params"]["goal_region"] = {"min_x": 4.0, "min_z": 1.0, "max_x": 4.5, "max_z": 1.5}
    bound, fields = bind_track_r(GoalSpec.model_validate(doc), SCENE)
    light = next(o for o in bound.obligations if o.id == "OB-LIGHT")
    assert light.params.sun is not None
    assert (light.params.sun.azimuth_deg, light.params.sun.elevation_deg) == (
        SCENE["lighting"]["sun"]["azimuth_deg"],
        SCENE["lighting"]["sun"]["elevation_deg"],
    )
    assert (
        light.params.light_poses["lamp_living"].model_dump(mode="json")
        == SCENE["lighting"]["lights"]["lamp_living"]["pose"]
    )
    robot = bound.robot_obligation().params
    spawn, goal = (
        SCENE["robots"]["jackal_0"]["spawn"]["position"],
        SCENE["robots"]["jackal_0"]["goal"],
    )
    assert robot.start_region.max_x - robot.start_region.min_x == pytest.approx(
        2 * START_REGION_HALF_M
    )
    assert robot.goal_region.contains(goal["x"], goal["z"]) and robot.start_region.contains(
        spawn["x"], spawn["z"]
    )
    assert GOAL_REGION_HALF_M == 0.25 and robot.goal_region.max_x - goal["x"] == pytest.approx(0.25)
    assert {f["bound_from"] for f in fields} == {"clean_reference"} and len(fields) == 4
    import runpy

    diff = runpy.run_path(str(REPO / "scripts" / "stage3_goal_diff.py"))
    scene = SceneSpec.model_validate(SCENE)
    assert diff["clean_scene_check"](bound, scene, CAT) == []
    # nothing but those fields changed
    before, after = (
        GoalSpec.model_validate(doc).model_dump(mode="json"),
        bound.model_dump(mode="json"),
    )
    assert {k: v for k, v in before.items() if k != "obligations"} == {
        k: v for k, v in after.items() if k != "obligations"
    }


def test_a_protected_light_is_refused() -> None:
    model = Scripted(_reply(protected_ids=[*GOAL["protected_ids"], "sun"]), _reply())
    result = GoalCompiler(model, CAT).compile(PROMPT, family="apartment_v1", scene=SCENE)
    assert "never protected" in (result.record["attempts"][0]["error"] or "")


def test_the_acceptance_reports_a_missing_required_entity() -> None:
    from scenelab.contracts.v2.goal import GoalSpec
    from scenelab.runs_v2.goal_compiler import bind_track_r, root_problems

    bound, _ = bind_track_r(GoalSpec.model_validate(GOAL), SCENE)
    doc = json.loads(json.dumps(SCENE))
    req = next(h["id"] for h in GOAL["hard_constraints"] if h["collection"] == "objects")
    del doc["objects"][req]
    problems = root_problems(bound, SceneSpec.model_validate(doc), CAT)
    assert any(p.startswith("H.required_entities") and req in p for p in problems)


def test_only_the_humanoids_close_pass_distance_is_still_listed_as_a_placeholder() -> None:
    """DEC-58 (26 Oct) adopted the table: the Jackal's close-pass distance is decided and no longer listed.  The
    humanoid's follows r_h at G1b: an OB-PROX at its conventions' value is listed, a feature's distance 0 and a distance
    the prompt stated are not."""
    from scenelab.contracts.v2.goal import GoalSpec
    from scenelab.runs_v2.goal_compiler import OB_PROX_OBJECT_DISTANCE_M, placeholders

    def goal(prefab: str) -> dict[str, Any]:
        doc = json.loads(json.dumps(GOAL))
        robot = next(ob for ob in doc["obligations"] if ob["id"] == "OB-ROBOT")
        robot["params"]["prefab_id"] = prefab
        doc["test_profile"] = doc["test_profile"].split("/")[0] + (
            "/humanoid" if prefab.startswith("humanoid") else "/jackal"
        )
        doc["obligations"] += [
            {
                "id": "OB-PROX",
                "subject_ids": ["sofa_01"],
                "params": {
                    "robot_id": "jackal_0",
                    "max_distance_m": OB_PROX_OBJECT_DISTANCE_M[prefab],
                    "min_count": 1,
                },
            },
            {
                "id": "OB-PROX",
                "subject_ids": ["tv_cabinet_01"],
                "params": {"robot_id": "jackal_0", "max_distance_m": 0.3, "min_count": 1},
            },
        ]
        return doc

    assert placeholders(GoalSpec.model_validate(goal("jackal_ab_v1"))) == []
    doc = goal("humanoid_kin_v1")
    listed = placeholders(GoalSpec.model_validate(doc))
    assert [p["path"] for p in listed] == [
        f"/obligations/{len(doc['obligations']) - 2}/params/max_distance_m"
    ]
    assert "r_h at G1b" in listed[0]["placeholder_for"]


def test_an_ob_prox_distance_of_the_models_own_is_refused() -> None:
    """RB's review (23 Oct): the close-pass distance is the conventions' value, never the model's."""
    doc = json.loads(_reply())
    doc["obligations"].append(
        {
            "id": "OB-PROX",
            "subject_ids": ["cart_01"],
            "params": {"robot_id": "jackal_0", "max_distance_m": 0.5, "min_count": 1},
        }
    )
    result = GoalCompiler(Scripted(json.dumps(doc), _reply()), CAT).compile(
        PROMPT, family="apartment_v1", scene=SCENE
    )
    assert "never choose a distance" in (result.record["attempts"][0]["error"] or "")
    doc["obligations"][-1]["params"]["max_distance_m"] = 0.0  # an object is not crossed at 0
    result = GoalCompiler(Scripted(json.dumps(doc), _reply()), CAT).compile(
        PROMPT, family="apartment_v1", scene=SCENE
    )
    assert "neither 0" in (result.record["attempts"][0]["error"] or "")


def test_the_places_a_prompt_names_but_the_goalspec_does_not_require_are_listed() -> None:
    from scenelab.contracts.v2.goal import GoalSpec
    from scenelab.runs_v2.goal_compiler import named_unrequired

    goal = GoalSpec.model_validate(GOAL)
    prompt = (
        "The Jackal carries a parcel from the hall into the living room; the store-room door swings open and the "
        "kitchen lamp is on, with late-afternoon light through the west window."
    )
    listed = {x["id"] for x in named_unrequired(prompt, goal, entity_index(SCENE))}
    assert listed == {"kitchen", "door_store"}  # hall, living, store and west_window are required
    track_g = {x["phrase"] for x in named_unrequired(prompt, goal)}
    assert "kitchen" in track_g and "west window" not in track_g


def test_a_placed_light_left_out_of_ob_light_is_refused() -> None:
    """The manager's fix (i) of 23 Oct: every light the prompt places (a required light) is fixed by OB-LIGHT."""
    doc = json.loads(_reply())
    doc["hard_constraints"].append(
        {"kind": "required_entity", "collection": "lights", "id": "lamp_living", "asset_ids": []}
    )
    result = GoalCompiler(Scripted(json.dumps(doc), _reply()), CAT).compile(
        PROMPT, family="apartment_v1", scene=SCENE
    )
    assert "add ['lamp_living'] to OB-LIGHT" in (result.record["attempts"][0]["error"] or "")


def test_a_light_fixed_without_a_pose_is_refused_with_the_pose_shape() -> None:
    """G-AJ-02 (23 Oct): told only to add its lamps to OB-LIGHT, the model added them without poses and the schema's
    error named neither the lights nor what a pose is; the retry now says both (a shape, never a value)."""
    doc = json.loads(_reply())
    doc["hard_constraints"].append(
        {"kind": "required_entity", "collection": "lights", "id": "lamp_living", "asset_ids": []}
    )
    light = next(ob for ob in doc["obligations"] if ob["id"] == "OB-LIGHT")
    light["subject_ids"].append("lamp_living")
    model = Scripted(json.dumps(doc), _reply())
    result = GoalCompiler(model, CAT).compile(PROMPT, family="apartment_v1")
    error = result.record["attempts"][0]["error"] or ""
    assert "OB-LIGHT fixes ['lamp_living'] without a pose" in error
    assert '"pitch_deg"' in error and '"position"' in error
    assert "OB-LIGHT fixes ['lamp_living']" in _texts(model.calls[1])
    left_out = json.loads(_reply())
    left_out["hard_constraints"] = doc["hard_constraints"]
    result = GoalCompiler(Scripted(json.dumps(left_out), _reply()), CAT).compile(
        PROMPT, family="apartment_v1"
    )
    assert "a pose for each to its params.light_poses" in (
        result.record["attempts"][0]["error"] or ""
    )


def test_a_close_pass_requires_every_object_it_names() -> None:
    """The manager's fix (ii) of 23 Oct: "past X and Y" requires both, so min_count is the number of subjects."""
    from scenelab.runs_v2.goal_compiler import OB_PROX_OBJECT_DISTANCE_M

    doc = json.loads(_reply())
    doc["obligations"].append(
        {
            "id": "OB-PROX",
            "subject_ids": ["sofa_01", "tv_cabinet_01"],
            "params": {
                "robot_id": "jackal_0",
                "max_distance_m": OB_PROX_OBJECT_DISTANCE_M["jackal_ab_v1"],
                "min_count": 1,
            },
        }
    )
    result = GoalCompiler(Scripted(json.dumps(doc), _reply()), CAT).compile(
        PROMPT, family="apartment_v1", scene=SCENE
    )
    assert "must be the number of its subjects (2)" in (result.record["attempts"][0]["error"] or "")


def test_relation_bounds_come_from_the_convention_table() -> None:
    """Lane A's relation convention table (23 Oct): the reply names each relation's words in the prompt, the system
    sets the bound from the table, and a wording outside it, a wrong kind or a bound of the reply's own is refused."""
    from scenelab.contracts.v2 import relation_conventions as rc

    prompt = (
        "The Jackal carries a parcel from the hall into the living room, where the sofa faces the television on its "
        "cabinet and the robot squeezes past the coffee table."
    )
    rels = [
        {"kind": "facing", "a": "sofa_01", "b": "tv_01"},
        {"kind": "on", "a": "tv_01", "b": "tv_cabinet_01"},
    ]
    ok = _reply(
        relations=rels, relation_wordings=["the sofa faces the television", "on its cabinet"]
    )
    result = GoalCompiler(Scripted(ok), CAT).compile(prompt, family="apartment_v1", scene=SCENE)
    got = {
        (r.kind, r.a, r.b): r.params.model_dump(exclude_none=True) for r in result.goal.relations
    }
    assert got == {
        ("facing", "sofa_01", "tv_01"): {
            "max_angle_deg": rc.CONVENTIONS["facing"].bound["apartment_v1"]
        },
        ("on", "tv_01", "tv_cabinet_01"): {},
    }
    assert [r["class"] for r in result.record["relations_from_table"]] == ["facing", "support"]
    for bad, why in (
        (_reply(relations=rels[:1], relation_wordings=["squeezes past"]), "not_relations"),
        (
            _reply(relations=rels[:1], relation_wordings=["beside the sofa"]),
            "not the prompt's own words",
        ),
        (
            _reply(relations=[{**rels[0], "kind": "near"}], relation_wordings=["the sofa faces"]),
            "is a 'facing'",
        ),
        (
            _reply(
                relations=[{**rels[0], "params": {"max_angle_deg": 30.0}}],
                relation_wordings=["the sofa faces"],
            ),
            "its bound is the table's",
        ),
        (_reply(relations=rels), "give relation_wordings"),
    ):
        r = GoalCompiler(Scripted(bad, ok), CAT).compile(prompt, family="apartment_v1", scene=SCENE)
        assert why in (r.record["attempts"][0]["error"] or ""), why


def test_a_near_relation_with_the_robot_takes_at_least_the_robot_floor() -> None:
    from scenelab.contracts.v2 import relation_conventions as rc

    prompt = "The Jackal starts beside the cleaning cart and carries a parcel into the living room."
    rel = [{"kind": "near", "a": "jackal_0", "b": "cart_01"}]
    r = GoalCompiler(
        Scripted(_reply(relations=rel, relation_wordings=["beside the cleaning cart"])), CAT
    ).compile(prompt, family="apartment_v1", scene=SCENE)
    floor = rc.CONVENTIONS["robot_adjacent"].bound["apartment_v1"]
    assert r.goal.relations[0].params.max_distance_m == max(
        rc.CONVENTIONS["adjacent"].bound["apartment_v1"], floor
    )


def test_the_close_pass_distance_is_the_tables() -> None:
    from scenelab.contracts.v2 import relation_conventions as rc
    from scenelab.runs_v2.goal_compiler import OB_PROX_OBJECT_DISTANCE_M

    assert {
        "jackal_ab_v1": rc.CLOSE_PASS_M["jackal"],
        "humanoid_kin_v1": rc.CLOSE_PASS_M["humanoid"],
    } == OB_PROX_OBJECT_DISTANCE_M
