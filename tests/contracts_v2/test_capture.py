"""The capture profile (S3-B30; 05 §12.1): camera poses are a function of the frozen GoalSpec alone."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from scenelab.contracts.v2.capture import (
    RULE,
    CaptureProfile,
    ChaseCamera,
    FixedCamera,
    capture_profile,
    rule_sha256,
)
from scenelab.contracts.v2.goal import CAMERAS_OF_FAMILY, SHADOW_CAMERA_OF_FAMILY, GoalSpec

REPO = Path(__file__).resolve().parents[2]
APARTMENT = GoalSpec.model_validate_json(
    (REPO / "catalogue/apartment_v1/reference/goal.json").read_bytes()
)
YARD = GoalSpec.model_validate_json(
    (REPO / "fixtures/v2/goals/street_yard_canonical.json").read_bytes()
)


def _with_regions(goal: GoalSpec, start: dict[str, float], end: dict[str, float]) -> GoalSpec:
    data = json.loads(goal.model_dump_json())
    robot = next(o for o in data["obligations"] if o["id"] == "OB-ROBOT")
    robot["params"]["start_region"] = start
    robot["params"]["goal_region"] = end
    return GoalSpec.model_validate(data)


def _centre(region: dict[str, float]) -> tuple[float, float]:
    return ((region["min_x"] + region["max_x"]) / 2, (region["min_z"] + region["max_z"]) / 2)


@pytest.mark.parametrize("goal", [APARTMENT, YARD], ids=["apartment", "yard"])
def test_every_family_camera_is_placed_and_the_schedule_is_the_plans(goal: GoalSpec) -> None:
    profile = capture_profile(goal)
    assert list(profile.cameras) == list(CAMERAS_OF_FAMILY[goal.family])
    assert isinstance(profile.cameras["chase"], ChaseCamera)
    assert profile.cameras["chase"].robot_id == goal.robot_obligation().subject_ids[0]
    assert profile.canonical.times_s == [0.0, 10.0, 20.0]
    assert len(profile.canonical.cameras) * len(profile.canonical.times_s) == 9  # "exactly nine"
    a, b = profile.streams
    assert (a.name, a.camera, a.period_s, a.samples, a.width, a.height) == (
        "A",
        "chase",
        0.5,
        61,
        640,
        360,
    )
    assert (b.name, b.camera, b.period_s, b.samples, b.width, b.height) == (
        "B",
        SHADOW_CAMERA_OF_FAMILY[goal.family],
        1.0,
        31,
        1280,
        720,
    )
    assert profile.rule_sha256 == rule_sha256()


def test_the_profile_is_deterministic_and_round_trips() -> None:
    first, second = capture_profile(APARTMENT), capture_profile(APARTMENT)
    assert first.canonical_json() == second.canonical_json() and first.sha256() == second.sha256()
    assert CaptureProfile.model_validate_json(first.canonical_json()) == first


def test_the_doorway_camera_stands_on_the_start_regions_edge_nearest_the_goal() -> None:
    start = {"min_x": 0.5, "min_z": 0.5, "max_x": 2.0, "max_z": 3.0}
    end = {"min_x": 1.3, "min_z": 4.35, "max_x": 2.0, "max_z": 4.95}
    cam = capture_profile(_with_regions(APARTMENT, start, end)).cameras["doorway_fixed"]
    assert isinstance(cam, FixedCamera)
    gx, gz = _centre(end)
    assert (cam.position.x, cam.position.y, cam.position.z) == (gx, 1.6, 3.0)
    assert (cam.look_at.x, cam.look_at.y, cam.look_at.z) == (gx, 0.0, gz)
    assert cam.vfov_deg == 60.0


def test_the_room_camera_looks_back_from_the_goal_regions_far_edge_towards_the_start() -> None:
    start = {"min_x": 0.5, "min_z": 1.0, "max_x": 1.5, "max_z": 2.0}
    end = {"min_x": 5.0, "min_z": 0.5, "max_x": 7.0, "max_z": 2.5}
    cam = capture_profile(_with_regions(APARTMENT, start, end)).cameras["room_fixed"]
    assert isinstance(cam, FixedCamera)
    assert (cam.position.x, cam.position.y, cam.position.z) == (7.0, 2.2, 1.5)
    assert cam.vfov_deg == 70.0
    # aimed back along the line to the start-region centre (1.0, 1.5), pitched 55 degrees down
    reach = 2.2 / math.tan(math.radians(55.0))
    assert (cam.look_at.x, cam.look_at.y, cam.look_at.z) == pytest.approx((7.0 - reach, 0.0, 1.5))


def test_the_room_camera_sees_the_whole_goal_region_whatever_its_size() -> None:
    """The frame's lower edge meets the floor at the camera's foot, so the goal region, which starts there and runs back
    towards the start, lies in the lower part of the frame however small it is (the old rule framed a 1 m region with a
    20 degree view straight down)."""
    start = {"min_x": 0.5, "min_z": 0.5, "max_x": 2.0, "max_z": 3.0}
    for end in (
        {"min_x": 6.0, "min_z": 1.0, "max_x": 7.0, "max_z": 2.0},  # the reference apartment's
        {"min_x": 6.0, "min_z": 1.4, "max_x": 6.2, "max_z": 1.6},
        {"min_x": 4.0, "min_z": 0.0, "max_x": 8.0, "max_z": 4.0},
    ):
        cam = capture_profile(_with_regions(APARTMENT, start, end)).cameras["room_fixed"]
        assert isinstance(cam, FixedCamera)
        eye = (cam.position.x, cam.position.y, cam.position.z)
        aim = (cam.look_at.x - eye[0], -eye[1], cam.look_at.z - eye[2])
        pitch = math.degrees(math.atan2(-aim[1], math.hypot(aim[0], aim[2])))
        assert pitch + cam.vfov_deg / 2 == pytest.approx(90.0)  # the lower edge looks straight down
        # the region's nearest point to the start is above the lower edge and below the centre's far reach
        near = math.hypot(cam.position.x - end["min_x"], 0.0)
        assert 90.0 - cam.vfov_deg <= math.degrees(math.atan2(eye[1], near)) <= 90.0


def test_the_chase_rig_is_high_and_steep_and_sees_over_a_wall_behind_the_robot() -> None:
    """The operator's chase rig (a), 22 Oct: GoalSpec-only, high and steep. A 2.6 m wall at the Jackal's navigation radius
    (0.455 m) behind its root does not hide the robot's rear edge (0.23 m behind the root) from the rig."""
    cam = capture_profile(APARTMENT).cameras["chase"]
    assert isinstance(cam, ChaseCamera)
    assert (cam.back_m, cam.up_m, cam.ahead_m, cam.vfov_deg) == (0.5, 3.4, 0.5, 60.0)
    pitch = math.degrees(math.atan2(cam.up_m, cam.back_m + cam.ahead_m))
    assert 70.0 <= pitch <= 80.0
    wall, rear, top = -0.455, -0.23, 2.6
    eye = (-cam.back_m, cam.up_m)
    height_at_wall = eye[1] + (0.06 - eye[1]) * (wall - eye[0]) / (rear - eye[0])
    assert height_at_wall > top


def test_the_yard_cameras_follow_their_rules() -> None:
    start = {"min_x": 0.0, "min_z": 0.0, "max_x": 2.0, "max_z": 1.0}
    end = {"min_x": 5.0, "min_z": 9.0, "max_x": 7.0, "max_z": 11.0}
    profile = capture_profile(_with_regions(YARD, start, end))
    yard, gate = profile.cameras["yard_fixed"], profile.cameras["gate_fixed"]
    assert isinstance(yard, FixedCamera) and isinstance(gate, FixedCamera)
    # 6 m above the start region's edge farthest from the goal, looking at the goal region's centre
    assert (yard.position.x, yard.position.y, yard.position.z) == (0.0, 6.0, 0.5)  # 11.24 m away
    assert (yard.look_at.x, yard.look_at.z) == (6.0, 10.0) and yard.vfov_deg == 40.0
    # no gate in the GoalSpec: the goal region's edge facing the start, looking at the start
    assert (gate.position.x, gate.position.y, gate.position.z) == (6.0, 1.6, 9.0)
    assert (gate.look_at.x, gate.look_at.z) == (1.0, 0.5)


def test_the_heldout_camera_mirrors_stream_b_about_the_start_goal_axis() -> None:
    start = {"min_x": 0.0, "min_z": 0.0, "max_x": 2.0, "max_z": 2.0}
    end = {"min_x": 4.0, "min_z": 4.0, "max_x": 6.0, "max_z": 6.0}
    profile = capture_profile(_with_regions(APARTMENT, start, end))
    b, held = profile.cameras["doorway_fixed"], profile.heldout_camera
    assert isinstance(b, FixedCamera)
    # the axis is the diagonal x = z: a mirror swaps x and z
    assert (held.position.x, held.position.z) == pytest.approx((b.position.z, b.position.x))
    assert (held.look_at.x, held.look_at.z) == pytest.approx((b.look_at.z, b.look_at.x))
    assert held.position.y == b.position.y and held.vfov_deg == b.vfov_deg


def test_a_change_of_any_rule_constant_changes_the_rule_hash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = rule_sha256()
    changed = json.loads(json.dumps(RULE))
    changed["doorway_fixed"]["height_m"] = 1.7
    monkeypatch.setattr("scenelab.contracts.v2.capture.RULE", changed)
    assert rule_sha256() != before
