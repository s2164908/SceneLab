"""S3-B25: the Jackal tracking analysis (``scripts/stage3_jackal_tracking.py``): percentiles, the geometry it measures with, and what it counts as a baked obstacle on the apartment."""

from __future__ import annotations

import math
import runpy
from pathlib import Path

import pytest

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import Obb2
from scenelab.contracts.v2.scene import SceneSpec
from tests.contracts_v2.conftest import CATALOGUE_OF

REPO = Path(__file__).resolve().parents[2]
MODULE = runpy.run_path(str(REPO / "scripts" / "stage3_jackal_tracking.py"))


def test_percentiles_interpolate_between_the_ranked_values() -> None:
    percentile = MODULE["percentile"]
    values = [0.0, 1.0, 2.0, 3.0, 4.0]
    assert percentile(values, 50) == 2.0
    assert percentile(values, 99) == pytest.approx(3.96)
    assert percentile(values, 100) == 4.0
    assert math.isnan(percentile([], 50))


def test_a_point_on_a_polyline_has_no_cross_track_error_and_one_beside_it_has_its_offset() -> None:
    nearest = MODULE["nearest_on_polyline"]
    poly = [(0.0, 0.0), (0.0, 2.0), (2.0, 2.0)]
    assert nearest((0.0, 1.0), poly)[0] == pytest.approx(0.0)
    distance, point, direction = nearest((0.3, 1.0), poly)
    assert distance == pytest.approx(0.3) and point == pytest.approx((0.0, 1.0))
    assert direction == pytest.approx((0.0, 1.0))
    assert nearest((1.0, 2.5), poly)[0] == pytest.approx(0.5)


def test_the_distance_between_two_boxes_is_zero_when_they_overlap_even_without_a_corner_inside() -> (
    None
):
    distance = MODULE["box_box_distance"]
    wall = Obb2(0.0, 0.0, 0.01, 2.0, 0.0)  # thin and long, along z
    assert distance(Obb2(0.5, 0.0, 0.2, 0.2, 0.0), wall) == pytest.approx(0.29)
    assert distance(Obb2(0.0, 0.0, 0.2, 0.2, 0.0), wall) == 0.0
    cross = Obb2(
        0.0, 0.0, 2.0, 0.01, 0.0
    )  # a plus shape: the edges cross, no corner is inside the other
    assert distance(cross, wall) == 0.0
    # turned 45 degrees the robot's corner reaches further than its half width
    turned = distance(Obb2(0.6, 0.0, 0.2, 0.2, 45.0), wall)
    assert turned == pytest.approx(0.6 - 0.01 - 0.2 * math.sqrt(2))


def test_the_gap_beside_a_path_counts_the_obstacles_on_each_side_and_not_the_one_ahead() -> None:
    side_gaps = MODULE["side_gaps"]
    left = (
        "a",
        Obb2(-0.5, 0.0, 0.1, 1.0, 0.0),
    )  # its face 0.4 m to the left of x = 0 (heading +z: left is -x)
    right = ("b", Obb2(0.6, 0.0, 0.1, 1.0, 0.0))  # its face 0.5 m to the right
    ahead = ("c", Obb2(0.0, 1.3, 0.5, 0.1, 0.0))  # across the path, 1.2 m on
    assert side_gaps((0.0, 0.0), (0.0, 1.0), [left, right, ahead]) == pytest.approx((0.4, 0.5))
    assert side_gaps((0.0, 0.0), (0.0, 1.0), [ahead]) == (math.inf, math.inf)


def test_the_baked_obstacles_are_the_static_bodies_and_the_walls_not_the_props_the_planner_cannot_see() -> (
    None
):
    spec = SceneSpec.model_validate_json(
        (REPO / "fixtures" / "v2" / "scenes" / "apartment_canonical.json").read_bytes()
    )
    catalogue = Catalogue.model_validate_json(
        (REPO / "fixtures" / "v2" / "catalogues" / f"{CATALOGUE_OF['apartment']}.json").read_bytes()
    )
    classes = MODULE["solids"](spec, catalogue)
    baked = dict(classes["baked"])
    unseen = dict(classes["unseen"])
    assert "table_01" in baked  # static body, obstacle_static
    assert (
        "chair_01" in unseen and "chair_01" not in baked
    )  # a dynamic prop: the planner does not see it
    assert "mug_01" not in unseen  # on the table at 0.75 m: the robot passes under
    assert (
        "shelf_01" not in baked and "shelf_01" not in unseen
    )  # hangs at 1.4 m: the robot passes under
    assert "cart_01" not in baked and "door_01" not in baked  # scripted movers are in no class
    assert not any(k in unseen for k in ("cart_01", "door_01"))
    assert any(
        key.startswith("kitchen_units/") for key in baked
    )  # motif members take their asset's roles
    assert any(key.startswith("wall:") for key in baked)
    assert classes["carved"] == []  # the door, the one carving object, is a scripted mover
    assert MODULE["mover_ids_of"](spec) == {"cart_01", "door_01"}
