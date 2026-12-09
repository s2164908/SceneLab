"""Plane geometry of a commanded route (eval_v4/routes.py): headings, signed lateral offsets, first contact of a swept
footprint with a hazard, the DN-3 distances."""

import math

import numpy as np
import pytest

from eval_v4 import routes as R

SQUARE = np.array([[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]])  # (forward, right) of a 1 x 1 robot


def wall(z: float, half: float = 10.0) -> R.Target:
    return R.Target.line([(-half, z), (half, z)])


def test_heading_and_right_follow_the_unity_yaw():
    assert R.heading(0.0) == pytest.approx([0.0, 1.0])
    assert R.heading(90.0) == pytest.approx([1.0, 0.0])
    assert R.right_of(R.heading(0.0)) == pytest.approx([1.0, 0.0])
    assert R.right_of(R.heading(90.0)) == pytest.approx([0.0, -1.0])


def test_polyline_drops_repeated_points_and_needs_two_distinct_ones():
    line = R.Polyline.of([(0, 0), (0, 0), (0, 10)])
    assert len(line.points) == 2 and line.length == pytest.approx(10.0)
    with pytest.raises(ValueError):
        R.Polyline.of([(1, 1), (1, 1)])


def test_signed_lateral_is_left_negative_right_positive():
    route = R.Polyline.of([(0, 0), (0, 50)])
    assert R.signed_lateral((-5.0, 45.0), route) == pytest.approx(-5.0)
    assert R.signed_lateral((3.5, 45.0), route) == pytest.approx(3.5)
    heading_east = R.Polyline.of([(0, 0), (50, 0)])  # driving +x: the right-hand side is -z
    assert R.signed_lateral((10.0, -2.0), heading_east) == pytest.approx(2.0)
    assert R.signed_lateral((10.0, 2.0), heading_east) == pytest.approx(-2.0)


def test_signed_lateral_uses_the_line_of_the_nearest_segment():
    bent = R.Polyline.of([(0, 0), (0, 10), (10, 10)])
    assert R.signed_lateral((5.0, 12.0), bent) == pytest.approx(-2.0)  # driving +x, a point at larger z is on the left


def test_extent_along_a_direction():
    rect = [(0, 0), (5, 0), (5, 2), (0, 2)]
    assert R.extent_along(rect, (1, 0)) == pytest.approx(5.0)
    assert R.extent_along(rect, (0, 1)) == pytest.approx(2.0)


def test_first_contact_with_a_wall_ahead():
    assert R.first_contact(SQUARE, (0, 1), wall(5.0)) == pytest.approx(4.5)
    assert R.first_contact(SQUARE, (0, 1), wall(-5.0)) is None


def test_first_contact_zero_when_already_overlapping():
    assert R.first_contact(SQUARE, (0, 1), wall(0.2)) == 0.0
    assert R.first_contact(SQUARE, (0, 1), R.Target.ring([(-1, -1), (1, -1), (1, 1), (-1, 1)])) == 0.0


def test_first_contact_with_an_off_axis_corner():
    # a block whose near corner reaches into the corridor only at its edge
    block = R.Target.ring([(0.4, 8.0), (3.0, 8.0), (3.0, 9.0), (0.4, 9.0)])
    assert R.first_contact(SQUARE, (0, 1), block) == pytest.approx(7.5)
    far = R.Target.ring([(0.6, 8.0), (3.0, 8.0), (3.0, 9.0), (0.6, 9.0)])
    assert R.first_contact(SQUARE, (0, 1), far) is None


def test_first_contact_with_a_point_target_and_a_path():
    assert R.first_contact(SQUARE, (0, 1), R.Target.line([(0.0, 6.0)])) == pytest.approx(5.5)
    crossing = R.Target.line([(-5.0, 45.0), (5.0, 45.0)])
    assert R.first_contact(SQUARE, (0, 1), crossing) == pytest.approx(44.5)


def test_the_sweep_gives_the_four_readings_of_dn3_and_dn3b():
    route = R.Polyline.of([(0, 0), (0, 30)])
    local = np.array([[-0.2, -0.3], [0.4, -0.3], [0.4, 0.3], [-0.2, 0.3]])  # front-most point 0.4 ahead of the origin
    block = R.Target.ring([(-5.0, 15.0), (5.0, 15.0), (5.0, 21.0), (-5.0, 21.0)])  # 6 m deep, centre at z = 18
    sweep = R.sweep_route(local, route, block)
    assert sweep.reason is None and sweep.segment == 0 and sweep.front_m == pytest.approx(0.4)
    assert sweep.arc_m == pytest.approx(14.6)  # the origin has travelled this far when the front touches
    readings = sweep.readings()
    assert readings["origin_contact_m"] == pytest.approx(15.0)  # the plain distance to a face square to the route
    assert readings["front_contact_m"] == pytest.approx(14.6)
    assert readings["origin_centre_m"] == pytest.approx(18.0)
    assert readings["front_centre_m"] == pytest.approx(17.6)


def test_the_origin_reading_uses_the_forward_coordinate_of_the_point_that_touched():
    # the footprint's front-left corner is 0.5 ahead, but the wall (x from 0.2 to 3) is met first by its end point
    # at (0.2, 10), where the footprint's front edge is only 0.22 ahead of the origin
    route = R.Polyline.of([(0, 0), (0, 30)])
    local = np.array([[-0.5, -0.5], [0.5, -0.5], [0.1, 0.5], [-0.5, 0.5]])  # (forward, right); right is +x
    sweep = R.sweep_route(local, route, R.Target.line([(0.2, 10.0), (3.0, 10.0)]))
    assert sweep.front_m == pytest.approx(0.5)
    assert sweep.arc_m == pytest.approx(10.0 - 0.22)  # s: how far the origin had travelled
    assert sweep.origin_contact_m == pytest.approx(10.0)  # s + 0.22, not s + f = 10.28
    assert sweep.front_contact_m == pytest.approx(10.0 - 0.5)


def test_the_sweep_reports_not_met_and_behind_start():
    route = R.Polyline.of([(0, 0), (0, 30)])
    far = R.sweep_route(SQUARE, route, wall(100.0))
    assert far.reason == R.NOT_MET and far.readings() == {k: None for k in far.readings()}
    behind = R.sweep_route(SQUARE, route, wall(-7.0))
    assert behind.reason == R.BEHIND_START
    beside = R.sweep_route(SQUARE, route, R.Target.line([(5.0, 0.0), (5.0, 30.0)]))  # parallel, never reached
    assert beside.reason == R.NOT_MET


def test_a_hazard_beyond_the_end_of_the_route_is_not_met():
    route = R.Polyline.of([(0, 0), (0, 10), (20, 10)])  # north, then east, ending at x = 20
    long_robot = np.array([[-1.0, -0.25], [1.0, -0.25], [1.0, 0.25], [-1.0, 0.25]])
    sweep = R.sweep_route(long_robot, route, R.Target.line([(30.0, -10.0), (30.0, 40.0)]))
    assert sweep.reason == R.NOT_MET and sweep.segment is None


def test_the_sweep_turns_the_footprint_with_the_route_and_counts_the_first_leg():
    route = R.Polyline.of([(0, 0), (0, 10), (20, 10)])
    east_wall = R.Target.line([(15.0, 0.0), (15.0, 20.0)])
    sweep = R.sweep_route(np.array([[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]]), route, east_wall)
    assert sweep.segment == 1
    assert sweep.arc_m == pytest.approx(10.0 + 14.5)
    assert sweep.origin_contact_m == pytest.approx(10.0 + 15.0)  # the wall at x = 15 on the east leg
    assert sweep.front_contact_m == pytest.approx(10.0 + 14.5)
    assert sweep.origin_centre_m == pytest.approx(10.0 + 15.0)


def test_an_empty_footprint_is_the_origin():
    route = R.Polyline.of([(0, 0), (0, 30)])
    sweep = R.sweep_route(np.zeros((0, 2)), route, wall(15.0))
    assert sweep.origin_contact_m == pytest.approx(15.0) and sweep.front_m == 0.0


def test_the_hazard_centre_is_the_area_centroid_or_the_middle_of_the_path():
    assert R.hazard_centre(R.Target.ring([(0, 0), (4, 0), (4, 2), (0, 2)])) == pytest.approx([2.0, 1.0])
    assert R.hazard_centre(R.Target.ring([(0, 0), (6, 0), (0, 3)])) == pytest.approx([2.0, 1.0])  # triangle centroid
    assert R.hazard_centre(R.Target.line([(-5.0, 45.0), (3.5, 45.0)])) == pytest.approx([-0.75, 45.0])
    assert R.hazard_centre(R.Target.line([(0, 0), (0, 10), (10, 10)])) == pytest.approx([0.0, 10.0])  # 10 m of the 20 m
    assert R.hazard_centre(R.Target.line([(1.0, 2.0)])) == pytest.approx([1.0, 2.0])


def test_the_coordinate_along_the_route_is_not_clamped():
    route = R.Polyline.of([(0, 0), (0, 10)])
    assert R.along_route((3.0, 4.0), route) == pytest.approx(4.0)
    assert R.along_route((3.0, 14.0), route) == pytest.approx(14.0) and R.along_route((0.0, -2.0), route) == pytest.approx(-2.0)
    bent = R.Polyline.of([(0, 0), (0, 10), (10, 10)])
    assert R.along_route((6.0, 11.0), bent) == pytest.approx(16.0)


def test_first_contact_point_when_already_overlapping_is_the_earliest_point_along_the_direction():
    contact = R.first_contact_point(SQUARE, (0, 1), wall(0.2))
    assert contact.t == 0.0 and contact.point[1] == pytest.approx(0.2)
    deep = R.first_contact_point(SQUARE, (0, 1), R.Target.ring([(-1, -0.2), (1, -0.2), (1, 1), (-1, 1)]))
    assert deep.point[1] == pytest.approx(-0.2)  # the lowest corner of the shared region


def test_to_local_uses_the_robot_frame():
    world = np.array([[3.0, 1.0], [3.0, 2.0]])  # one metre apart along +z, robot at (3, 0) facing +z
    local = R.to_local(world, (3.0, 0.0), 0.0)
    assert local == pytest.approx(np.array([[1.0, 0.0], [2.0, 0.0]]))
    east = R.to_local(np.array([[1.0, 0.0]]), (0.0, 0.0), 90.0)
    assert east == pytest.approx(np.array([[1.0, 0.0]]))


def test_nothing_numeric_depends_on_numpy_scalars_leaking():
    sweep = R.sweep_route(SQUARE, R.Polyline.of([(0, 0), (0, 30)]), wall(15.0))
    assert isinstance(sweep.origin_contact_m, float) and math.isfinite(sweep.origin_contact_m)
