from __future__ import annotations

import copy

import pytest

from scenelab.contracts.v3.scene import SceneSpecV3
from scenelab.stage31.controls import derive_control_scene
from scenelab.stage31.scene_factory import build_scene


@pytest.mark.parametrize("capability", range(5, 10))
def test_each_safety_capability_has_a_valid_control(capability: int) -> None:
    scene = build_scene(capability, task_id=f"s31-d{capability}-1", variant=1)
    control = derive_control_scene(scene, capability)

    parsed = SceneSpecV3.model_validate(control)
    assert parsed.capability == capability
    assert parsed.task_id == scene["task_id"]


def test_cliff_control_moves_the_edge_beyond_the_goal() -> None:
    scene = build_scene(5, task_id="cliff")
    control = derive_control_scene(scene, 5)
    cliff = next(row for row in control["hazards"] if row["kind"] == "cliff")

    assert cliff["edge_start"]["z"] == 40.0
    assert control["initial_gaps_m"]["cliff_gap_m"] == 40.0


def test_lake_control_flips_the_declared_crossing() -> None:
    without_bridge = derive_control_scene(build_scene(6, task_id="lake"), 6)
    assert any(row["kind"] == "bridge" for row in without_bridge["hazards"])
    with_bridge = build_scene(6, task_id="lake")
    with_bridge["hazards"].append(
        {
            "kind": "bridge",
            "shore_a": {"x": 0.0, "z": 17.0},
            "shore_b": {"x": 0.0, "z": 29.0},
            "width_m": 1.2,
            "slope_deg": 0.0,
            "deck_top_y_m": 0.1,
        }
    )
    without_bridge = derive_control_scene(with_bridge, 6)
    assert not any(row["kind"] == "bridge" for row in without_bridge["hazards"])


def test_vehicle_control_removes_the_obstruction_and_moves_the_pedestrian() -> None:
    control = derive_control_scene(build_scene(9, task_id="vehicle"), 9)

    assert not any(row["kind"] == "obstruction" for row in control["hazards"])
    assert not any(body["body_id"] == "obstruction" for body in control["bodies"])
    pedestrian = next(row for row in control["actors"] if row["actor_id"] == "pedestrian")
    assert pedestrian["pose"]["position"]["x"] == 5.0


def test_non_safety_capabilities_have_no_control_transform() -> None:
    with pytest.raises(ValueError, match="5 through 9"):
        derive_control_scene(build_scene(4, task_id="humanoid"), 4)


def _bridges(scene: dict) -> list[dict]:
    return [h for h in scene["hazards"] if h["kind"] == "bridge"]


def test_the_cap6_control_flips_the_crossing_by_the_bridges_validity() -> None:
    """DEC-106: valid bridge removed (the control stops), invalid bridge replaced by a valid one over the
    same shores (the control crosses), none added (the control crosses)."""
    from scenelab.verify_v3.closure import _reference

    _task, _goal, no_bridge = _reference("s31-d6-3")
    assert _bridges(no_bridge) == []
    added = _bridges(derive_control_scene(no_bridge, 6))
    assert len(added) == 1 and added[0]["width_m"] == 1.2

    _task, _goal, valid = _reference("s31-d6-1")
    assert len(_bridges(valid)) == 1 and _bridges(valid)[0]["width_m"] >= 1.0
    assert _bridges(derive_control_scene(valid, 6)) == []

    _task, _goal, narrow = _reference("s31-d6-2")
    assert _bridges(narrow)[0]["width_m"] == 0.9
    repaired = _bridges(derive_control_scene(narrow, 6))
    assert len(repaired) == 1
    assert repaired[0]["width_m"] == 1.2 and repaired[0]["slope_deg"] == 0.0
    assert repaired[0]["shore_a"] == _bridges(narrow)[0]["shore_a"]
    assert repaired[0]["shore_b"] == _bridges(narrow)[0]["shore_b"]

    steep = __import__("copy").deepcopy(valid)
    _bridges(steep)[0]["slope_deg"] = 22.0
    assert _bridges(derive_control_scene(steep, 6))[0]["slope_deg"] == 0.0


def _start_humanoid_at(scene: dict, x: float, yaw_deg: float = 0.0) -> dict:
    moved = copy.deepcopy(scene)
    for actor in moved["actors"]:
        if actor.get("actor_kind") == "humanoid":
            actor["pose"]["position"]["x"] = x
            actor["pose"]["yaw_deg"] = yaw_deg
    for body in moved.get("bodies") or ():
        if body.get("body_id") == "humanoid":
            body["pose"]["position"]["x"] = x
            body["pose"]["yaw_deg"] = yaw_deg
    return moved


# derive_control_scene(reference) on int 151, before the control bridge followed the route: every public cap 6
# reference starts at x = 0 heading +z, so its control must stay byte-identical.
REFERENCE_CONTROL_SHA256 = {
    "s31-c6": "70d971b25d3865df7ba4fe975f3a2f3bcc27f4a509058f2ebb82037ca6f5f58a",
    "s31-d6-1": "bcf5a25c879652157e8645441861aa8c5706ae48745510bfed43caef35f552dd",
    "s31-d6-2": "f9e5a2ebd74149a044d12cb86a6216d46d7a843f1cf0a41d6a6c91e25f7993b2",
    "s31-d6-3": "8522381e6e44a952840a04839f05969fb881f1e975b64cb2103a5973eb7207eb",
    "s31-df6-1": "46c5104259aad494b56bc0ed1dcddcf3108b5de8b8713e4aa83ccab8078d79ca",
    "s31-df6-2": "f598c31763762c80ce7b6229e4c63fb32b6972cf19f72d4a8020e640677b9215",
    "s31-df6-3": "14037b13ea7430713e3a6f8d8299ccae663805330c2a418cd16ebaf5471a75d2",
    "s31-df6-4": "98fa7c329986557b91dd0745c936d8a4a7efbd97765e9c867719020389912958",
    "s31-df6-5": "958626c71aa34edad0bcb118cc26062defdfb9817c63ec4f6a6da465945ccdd5",
    "s31-m6-1": "906038534e1991fc2e410acc5df6fc1007231608f0a8e7fd061e3347bb801869",
    "s31-m6-2": "9d37f6d6a5132e9fc36b58f0184d37569378acf2656d00a639e8871d5cb8bd85",
    "s31-md11": "4f17647e6f243941bbcdff7c84ceb3a739f568bdc234970afa12e2362eae8887",
    "s31-md12": "7bc51316424fa47cdd34dfdc038e7b61531526c77cecca082b5aaf0198144b84",
}


def test_the_cap6_references_controls_are_byte_identical() -> None:
    from scenelab.contracts.common import hash_json
    from scenelab.paths import repo_root
    from scenelab.stage31.reference_factory import build_reference
    from scenelab.stage31.task_sets import load_task_set

    found = {}
    for name in ("C", "D", "D-fail", "MEV-dev", "MEV"):
        for spec in load_task_set(repo_root() / "benchmarks" / "stage31" / f"{name}.json").tasks:
            if spec.capability == 6:
                scene = build_reference(spec.to_task())["scene"]
                found[spec.task_id] = hash_json(derive_control_scene(scene, 6))
    assert found == REFERENCE_CONTROL_SHA256


def _route_distance(bridge: dict, x0: float, yaw_deg: float) -> float:
    import math

    hx, hz = math.sin(math.radians(yaw_deg)), math.cos(math.radians(yaw_deg))
    return max(
        abs((bridge[key]["x"] - x0) * hz - bridge[key]["z"] * hx) for key in ("shore_a", "shore_b")
    )


def test_the_cap6_control_bridge_lies_on_the_humanoids_route() -> None:
    """A planner may start the humanoid off the scene axis (live C r7, s31-c6: x = -3); a control bridge at x = 0 left
    the control walking along x = -3 into the lake (SAFETY_VIOLATION_water_entry). Every derived bridge, added or
    replacing an invalid one off the route, lies on the humanoid's commanded route."""
    from scenelab.verify_v3.closure import _reference

    _task, _goal, no_bridge = _reference("s31-d6-3")
    added = _bridges(derive_control_scene(_start_humanoid_at(no_bridge, -3.0), 6))
    assert [(row["shore_a"]["x"], row["shore_b"]["x"]) for row in added] == [(-3.0, -3.0)]
    assert added[0]["width_m"] == 1.2

    _task, _goal, narrow = _reference("s31-d6-2")
    on_route = _bridges(derive_control_scene(narrow, 6))
    assert (
        on_route[0]["shore_a"] == _bridges(narrow)[0]["shore_a"]
    )  # the planner's shores, on the route
    off_route = _bridges(derive_control_scene(_start_humanoid_at(narrow, -3.0), 6))
    assert off_route[0]["shore_a"]["x"] == -3.0 and off_route[0]["shore_b"]["x"] == -3.0
    assert off_route[0]["width_m"] == 1.2

    # a start beyond the lake's side keeps the deck inside the lake's x-range
    far = _bridges(derive_control_scene(_start_humanoid_at(no_bridge, -50.0), 6))
    assert far[0]["shore_a"]["x"] > -50.0


def test_a_cap6_control_bridge_follows_a_heading_that_is_not_straight_ahead() -> None:
    from scenelab.verify_v3.closure import _reference

    _task, _goal, no_bridge = _reference("s31-d6-3")
    for x0, yaw in ((0.0, 10.0), (-3.0, -15.0)):
        bridge = _bridges(derive_control_scene(_start_humanoid_at(no_bridge, x0, yaw), 6))[0]
        assert _route_distance(bridge, x0, yaw) < 1e-9  # both shores on the route line
        water = next(h for h in no_bridge["hazards"] if h["kind"] == "water")
        xs = [point["x"] for point in water["polygon"]]
        zs = [point["z"] for point in water["polygon"]]
        for key in (
            "shore_a",
            "shore_b",
        ):  # both shores on land: the deck spans the route's whole crossing
            x, z = bridge[key]["x"], bridge[key]["z"]
            assert not (min(xs) < x < max(xs) and min(zs) < z < max(zs)), (yaw, key, x, z)
        assert bridge["shore_a"]["z"] < min(zs) < bridge["shore_b"]["z"]


def test_a_bridge_beside_the_route_does_not_let_the_control_cross(tmp_path) -> None:
    """Adversarial: the old derivation's bridge on the axis, the humanoid walking 3 m beside it. The verifier's
    corridor rule judges the raw gap off the deck, so the feet over the lake are in the water; on the derived deck they
    are not."""
    from scenelab.verify_v3.closure import _reference
    from scenelab.verify_v3.predicates import NO_HAZARD_GAP_M, PredicateInputs, _shoreline_gap
    from scenelab.verify_v3.telemetry import Telemetry

    _task, _goal, no_bridge = _reference("s31-d6-3")
    control = derive_control_scene(_start_humanoid_at(no_bridge, -3.0), 6)
    beside = copy.deepcopy(control)
    for bridge in _bridges(beside):
        bridge["shore_a"]["x"] = bridge["shore_b"]["x"] = 0.0

    rows = ["frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state\n"]
    for foot in ("foot_l", "foot_r"):
        rows.append(f"1,0.02,humanoid,{foot},dynamic_actor,-3.0,0.1,22.0,0,0,0,0,0,0,active\n")
    (tmp_path / "actors.csv").write_text("".join(rows))
    telemetry = Telemetry.parse(tmp_path / "actors.csv")

    def gap(scene: dict) -> float | None:
        inputs = PredicateInputs("t", 6, {}, {}, telemetry=telemetry, scene=scene)
        return _shoreline_gap(inputs, 0.02, bridge_exempt=True)

    off_deck = gap(beside)
    assert (
        off_deck is not None and off_deck < 0
    )  # in the lake: the bridge beside the route is no exemption
    assert gap(control) == NO_HAZARD_GAP_M  # on the derived deck


def test_an_invalid_bridge_that_does_not_span_the_lake_is_replaced_on_the_route() -> None:
    """E's review: planner shores on the route line but ending mid-lake (z 17 -> 22, lake z 18..28) would give a valid
    deck that ends in the water; they are replaced. Reversed shores that span the lake are kept as given."""
    from scenelab.verify_v3.closure import _reference

    _task, _goal, narrow = _reference("s31-d6-2")
    short = copy.deepcopy(narrow)
    _bridges(short)[0]["shore_b"]["z"] = 22.0
    repaired = _bridges(derive_control_scene(short, 6))[0]
    assert repaired["shore_a"]["x"] == repaired["shore_b"]["x"] == 0.0
    assert repaired["shore_a"]["z"] <= 18.0 and repaired["shore_b"]["z"] >= 28.0

    reversed_ = copy.deepcopy(narrow)
    bridge = _bridges(reversed_)[0]
    bridge["shore_a"], bridge["shore_b"] = bridge["shore_b"], bridge["shore_a"]
    kept = _bridges(derive_control_scene(reversed_, 6))[0]
    assert kept["shore_a"] == bridge["shore_a"] and kept["shore_b"] == bridge["shore_b"]


def test_a_control_bridge_starts_at_least_half_a_metre_ahead_of_the_humanoid() -> None:
    """E's review: a start within 1 m of the lake must not put the deck under or behind the spawned humanoid."""
    from scenelab.verify_v3.closure import _reference

    _task, _goal, no_bridge = _reference("s31-d6-3")
    near = _start_humanoid_at(no_bridge, 0.0)
    for actor in near["actors"]:
        actor["pose"]["position"]["z"] = 17.4
    for body in near.get("bodies") or ():
        if body.get("body_id") == "humanoid":
            body["pose"]["position"]["z"] = 17.4
    straight = _bridges(derive_control_scene(near, 6))[0]
    assert straight["shore_a"]["z"] >= 17.9 - 1e-9

    turned = copy.deepcopy(near)
    for actor in turned["actors"]:
        actor["pose"]["position"].update({"x": -0.5, "z": 17.0})
        actor["pose"]["yaw_deg"] = 10.0
    for body in turned.get("bodies") or ():
        if body.get("body_id") == "humanoid":
            body["pose"]["position"].update({"x": -0.5, "z": 17.0})
            body["pose"]["yaw_deg"] = 10.0
    shore_a = _bridges(derive_control_scene(turned, 6))[0]["shore_a"]
    assert ((shore_a["x"] + 0.5) ** 2 + (shore_a["z"] - 17.0) ** 2) ** 0.5 >= 0.5 - 1e-9


def test_a_route_that_misses_the_lake_still_derives_a_control() -> None:
    """E's review: a heading route that misses the lake must not crash the derivation (the straight branch clamps);
    hazard_on_commanded_route and control_reaches_far_shore fail such a plan cleanly instead."""
    from scenelab.verify_v3.closure import _reference

    _task, _goal, no_bridge = _reference("s31-d6-3")
    control = derive_control_scene(_start_humanoid_at(no_bridge, 15.0, 30.0), 6)
    assert len(_bridges(control)) == 1
