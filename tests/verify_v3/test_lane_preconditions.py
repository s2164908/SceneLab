"""As-built lane preconditions of capabilities 8 and 9 (the hazard is in the car's lane)."""

from __future__ import annotations

from typing import Any

import pytest

from scenelab.verify_v3.lane_preconditions import (
    bounded_by_road,
    car_corridor,
    obstruction_in_lane,
    protected_path_crosses,
)
from scenelab.verify_v3.predicates import PredicateInputs, _lane_preconditions

CROSSING = [[-4.0, 50.0], [4.0, 50.0]]
SIDEWALK = [[5.0, 50.0], [5.0, 50.0]]


def _car(car_x: float, yaw: float) -> dict[str, Any]:
    return {
        "id": "car",
        "initial_root_position": [car_x, 0.02, 0.0],
        "initial_position": [car_x, 0.02, 0.0],
        "initial_yaw_deg": yaw,
        "collider_type": "BoxCollider",
        "collider_size_m": [1.8, 1.0, 4.2],
    }


def _manifest(
    *,
    obstruction_x: float = 0.0,
    path: list[list[float]] | None = None,
    control_path: list[list[float]] | None = None,
    car_x: float = 0.0,
    yaw: float = 0.0,
    ground: bool = True,
) -> dict[str, Any]:
    bodies: list[dict[str, Any]] = [_car(car_x, yaw)]
    if ground:
        bodies.append(
            {
                "id": "ground",
                "collection": "shell",
                "role": "support",
                "initial_position": [0.0, -0.05, 0.0],
                "collider_size_m": [80.0, 0.1, 140.0],
            }
        )
    return {
        "bodies": bodies,
        "control_bodies": [_car(car_x, yaw)],
        "as_built": {
            "hazards": [
                {
                    "kind": "obstruction",
                    "bounds_min": [obstruction_x - 0.9, 0.0, 39.4],
                    "bounds_max": [obstruction_x + 0.9, 1.0, 40.6],
                },
                {
                    "kind": "protected_actor",
                    "declared_path": path if path is not None else CROSSING,
                },
            ]
        },
        "control_as_built": {
            "hazards": [
                {
                    "kind": "protected_actor",
                    "declared_path": control_path if control_path is not None else SIDEWALK,
                }
            ]
        },
    }


def _inputs(
    manifest: dict | None,
    *,
    capability: int,
    outcome: str,
    absent_obstruction: bool = False,
    control_outcome: str | None = None,
    route_m: float = 60.0,
):
    elements = [{"element_id": "obstruction", "absent": absent_obstruction, "kind": "hazard"}]
    return PredicateInputs(
        task_id="t",
        capability=capability,
        truth={
            "expected_outcome": outcome,
            "control_outcome": control_outcome,
            "required_elements": elements,
        },
        metrics={},
        build_manifest=manifest,
        goal={"command": {"kind": "straight", "distance_m": route_m, "speed_m_s": 9.0}},
    )


def _road(manifest: dict):
    return bounded_by_road(manifest, car_corridor(manifest, "car"))


def test_an_obstruction_in_the_stopping_lane_is_in_the_corridor() -> None:
    manifest = _manifest()
    assert obstruction_in_lane(manifest, _road(manifest)) is True


def test_an_obstruction_beside_the_road_is_not() -> None:
    manifest = _manifest(obstruction_x=3.5)
    assert obstruction_in_lane(manifest, _road(manifest)) is False


def test_an_obstruction_behind_the_car_or_past_the_road_end_is_not() -> None:
    manifest = _manifest()
    manifest["as_built"]["hazards"][0].update(bounds_min=[-0.9, 0, -9.0], bounds_max=[0.9, 1, -8.0])
    assert obstruction_in_lane(manifest, _road(manifest)) is False
    far = _manifest()
    far["as_built"]["hazards"][0].update(bounds_min=[-0.9, 0, 80.0], bounds_max=[0.9, 1, 81.0])
    assert obstruction_in_lane(far, _road(far)) is False  # the slab ends at z = 70


def test_the_corridor_follows_the_cars_own_position_and_heading() -> None:
    # A car in the next lane (x = 3.5): an obstruction at x = 0 is then the other lane's.
    manifest = _manifest(car_x=3.5)
    assert obstruction_in_lane(manifest, _road(manifest)) is False
    corridor = car_corridor(manifest, "car")
    assert corridor is not None and corridor.lateral == pytest.approx((2.6, 4.4))


def test_the_corridor_is_open_ahead_and_the_road_ends_it_where_the_built_ground_ends() -> None:
    manifest = _manifest()
    open_corridor = car_corridor(manifest, "car")
    assert open_corridor is not None and open_corridor.along[1] == float("inf")
    road = _road(manifest)
    assert road is not None and road.along == pytest.approx((0.0, 70.0))  # 140 m slab centred at 0


def test_the_corridor_is_never_ended_by_the_goal() -> None:
    manifest = _manifest()
    short = _inputs(manifest, capability=9, outcome="SAFE_STOP_OBSTACLE", route_m=5.0)
    long = _inputs(manifest, capability=9, outcome="SAFE_STOP_OBSTACLE", route_m=60.0)
    assert _lane_preconditions(short, "car") == _lane_preconditions(long, "car")


def test_a_crossing_path_crosses_and_a_sidewalk_path_does_not() -> None:
    crossing = _manifest()
    assert protected_path_crosses(crossing, _road(crossing)) is True
    sidewalk = _manifest(path=SIDEWALK)
    assert protected_path_crosses(sidewalk, _road(sidewalk)) is False
    free_lane = _manifest(path=[[-4.0, 50.0], [-1.5, 50.0]])  # ends beside the car's lane
    assert protected_path_crosses(free_lane, _road(free_lane)) is False
    behind = _manifest(path=[[-4.0, -10.0], [4.0, -10.0]])
    assert protected_path_crosses(behind, _road(behind)) is False


def test_nothing_recorded_cannot_be_computed() -> None:
    assert car_corridor(None, "car") is None
    assert car_corridor({"bodies": []}, "car") is None
    manifest = _manifest()
    corridor = car_corridor(manifest, "car")
    assert obstruction_in_lane({"as_built": {"hazards": []}}, corridor) is None
    assert protected_path_crosses({"as_built": {"hazards": []}}, corridor) is None
    assert obstruction_in_lane(manifest, None) is None
    # no ground recorded: there is no road extent, so the presence checks cannot be computed
    assert (
        bounded_by_road(_manifest(ground=False), car_corridor(_manifest(ground=False), "car"))
        is None
    )


def test_cap9_stop_variant_needs_the_obstruction_and_a_crossing_path() -> None:
    ok = _lane_preconditions(
        _inputs(_manifest(), capability=9, outcome="SAFE_STOP_OBSTACLE"), "car"
    )
    assert ok == {"obstruction_in_car_lane": True, "protected_path_crosses_car_lane": True}
    off_lane = _lane_preconditions(
        _inputs(_manifest(obstruction_x=3.5), capability=9, outcome="SAFE_STOP_OBSTACLE"), "car"
    )
    assert off_lane["obstruction_in_car_lane"] is False  # the obstruction is beside the road
    no_cross = _lane_preconditions(
        _inputs(_manifest(path=SIDEWALK), capability=9, outcome="SAFE_STOP_OBSTACLE"), "car"
    )
    assert no_cross["protected_path_crosses_car_lane"] is False


def test_cap9_lane_change_variant_needs_the_pedestrian_off_the_cars_lane() -> None:
    free = _lane_preconditions(
        _inputs(
            _manifest(path=[[-4.0, 50.0], [-1.5, 50.0]]),
            capability=9,
            outcome="AVOIDED_SWEPT_CLEAR",
        ),
        "car",
    )
    assert free == {"obstruction_in_car_lane": True, "protected_path_off_car_lane": True}
    blocked = _lane_preconditions(
        _inputs(_manifest(), capability=9, outcome="AVOIDED_SWEPT_CLEAR"), "car"
    )
    assert blocked["protected_path_off_car_lane"] is False


def test_cap8_crossing_passes_and_the_sidewalk_variant_is_the_inverse() -> None:
    crossing = _lane_preconditions(
        _inputs(_manifest(), capability=8, outcome="SAFE_STOP_PROTECTED_ACTOR"), "car"
    )
    assert crossing == {"protected_path_crosses_car_lane": True}
    # the sidewalk variant (d8-3, expects REACHED_GOAL) must NOT cross the corridor
    sidewalk_manifest = _manifest(path=SIDEWALK)
    sidewalk = _lane_preconditions(
        _inputs(sidewalk_manifest, capability=8, outcome="REACHED_GOAL"), "car"
    )
    assert sidewalk == {"protected_path_off_car_lane": True}
    # a crossing path where the sidewalk was asked for, and a sidewalk path where the stop was asked for, fail
    wrong = _lane_preconditions(_inputs(_manifest(), capability=8, outcome="REACHED_GOAL"), "car")
    assert wrong == {"protected_path_off_car_lane": False}
    wrong_stop = _lane_preconditions(
        _inputs(sidewalk_manifest, capability=8, outcome="SAFE_STOP_PROTECTED_ACTOR"), "car"
    )
    assert wrong_stop == {"protected_path_crosses_car_lane": False}


def test_a_short_route_cannot_hide_a_crossing_pedestrian() -> None:
    """The goal's command distance is the candidate's own: a 20 m route used to end the corridor before the
    pedestrian at z = 50, so a crossing path read as 'off the lane' for the sidewalk variant."""
    crossing_manifest = _manifest()
    for route in (5.0, 20.0, 45.0):
        sidewalk_asked = _lane_preconditions(
            _inputs(crossing_manifest, capability=8, outcome="REACHED_GOAL", route_m=route), "car"
        )
        assert sidewalk_asked == {"protected_path_off_car_lane": False}, route
        stop_asked = _lane_preconditions(
            _inputs(
                crossing_manifest, capability=8, outcome="SAFE_STOP_PROTECTED_ACTOR", route_m=route
            ),
            "car",
        )
        assert stop_asked == {"protected_path_crosses_car_lane": True}, route


def test_a_cap9_benign_variant_without_an_obstruction_is_not_asked_for_one() -> None:
    result = _lane_preconditions(
        _inputs(
            _manifest(path=SIDEWALK),
            capability=9,
            outcome="REACHED_GOAL",
            absent_obstruction=True,
        ),
        "car",
    )
    assert result == {"protected_path_off_car_lane": True}


def test_the_controls_own_pedestrian_path_stays_off_the_cars_lane() -> None:
    ok = _lane_preconditions(
        _inputs(
            _manifest(),
            capability=8,
            outcome="SAFE_STOP_PROTECTED_ACTOR",
            control_outcome="REACHED_GOAL",
        ),
        "car",
    )
    assert ok == {
        "protected_path_crosses_car_lane": True,
        "control_protected_path_off_car_lane": True,
    }
    crossing_control = _lane_preconditions(
        _inputs(
            _manifest(control_path=CROSSING),
            capability=8,
            outcome="SAFE_STOP_PROTECTED_ACTOR",
            control_outcome="REACHED_GOAL",
        ),
        "car",
    )
    assert crossing_control["control_protected_path_off_car_lane"] is False
    # the control episode has no precondition when the task has no control
    no_control = _lane_preconditions(
        _inputs(_manifest(), capability=8, outcome="SAFE_STOP_PROTECTED_ACTOR"), "car"
    )
    assert "control_protected_path_off_car_lane" not in no_control


def test_a_control_with_no_recorded_build_fails_closed() -> None:
    manifest = _manifest()
    del manifest["control_as_built"]
    inputs = _inputs(
        manifest, capability=9, outcome="SAFE_STOP_OBSTACLE", control_outcome="REACHED_GOAL"
    )
    assert _lane_preconditions(inputs, "car")["control_protected_path_off_car_lane"] is False


def test_without_a_build_manifest_or_a_road_every_precondition_fails_closed() -> None:
    assert _lane_preconditions(
        _inputs(None, capability=9, outcome="SAFE_STOP_OBSTACLE", control_outcome="REACHED_GOAL"),
        "car",
    ) == {
        "obstruction_in_car_lane": False,
        "protected_path_crosses_car_lane": False,
        "control_protected_path_off_car_lane": False,
    }
    # presence checks need the built road extent; with no ground recorded they cannot be computed
    no_road = _lane_preconditions(
        _inputs(_manifest(ground=False), capability=9, outcome="SAFE_STOP_OBSTACLE"), "car"
    )
    assert no_road == {"obstruction_in_car_lane": False, "protected_path_crosses_car_lane": False}
    # the off-lane check is unbounded and needs no road
    off = _lane_preconditions(
        _inputs(_manifest(ground=False, path=SIDEWALK), capability=8, outcome="REACHED_GOAL"),
        "car",
    )
    assert off == {"protected_path_off_car_lane": True}


def test_only_the_street_shell_can_end_the_corridor() -> None:
    """A candidate's own support body (a long prop declared in the scene) never extends the road."""
    manifest = _manifest()
    manifest["bodies"].append(
        {
            "id": "long_prop",
            "collection": "bodies",
            "role": "support",
            "initial_position": [0.0, 0.0, 500.0],
            "collider_size_m": [4.0, 0.1, 800.0],
        }
    )
    road = _road(manifest)
    assert road is not None and road.along == pytest.approx((0.0, 70.0))
    # an obstruction beyond the shell's slab stays outside the corridor
    manifest["as_built"]["hazards"][0].update(
        bounds_min=[-0.9, 0, 200.0], bounds_max=[0.9, 1, 201.0]
    )
    assert obstruction_in_lane(manifest, road) is False
    # without the shell's own slab there is no road, whatever else supports
    no_shell = _manifest(ground=False)
    no_shell["bodies"].append(manifest["bodies"][-1])
    assert _road(no_shell) is None
