"""The canonical triplets' readers and the required-view measurements (S3-B30; 05 §11.3, §12.1).

The frames here are written in Python the way the Unity capture writes them (an 8-bit label mask, a half-float EXR with
ZIP compression, camera matrices built as Unity builds them); the real capture's files are checked by the S3-B30
evidence (``artifacts/s3b30-capture-rest-r1/``).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import OpenEXR
import pytest
from PIL import Image

from scenelab.contracts.v2.capture import MASK_LABELS
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.verify_v2.capture_frames import (
    REQUIRED_VIEW_RULE_V1,
    RequiredViewRule,
    _aim_point,
    aimed_region,
    canonical_frames,
    index_problems,
    label_stats,
    luminance,
    mask_stats,
    read_exr,
    read_mask,
    required_views_ok,
    required_views_verdict,
    view_regions,
)
from scenelab.verify_v2.shadows import _to_pixels
from tests.verify_v2.test_shadows import _look_at, _perspective

REPO = Path(__file__).resolve().parents[2]
GOAL = GoalSpec.model_validate_json(
    (REPO / "catalogue/street_yard_v1/reference/goal.json").read_bytes()
)
W, H = 320, 180
FLOOR, ROBOT, WALL = MASK_LABELS["floor"], MASK_LABELS["robot"], MASK_LABELS["wall"]


def _write_exr(path: Path, rgb: np.ndarray) -> None:
    header = {"compression": OpenEXR.ZIP_COMPRESSION, "type": OpenEXR.scanlineimage}
    channels = {c: rgb[..., i].astype(np.float16) for i, c in enumerate("RGB")}
    with OpenEXR.File(header, channels) as frame:
        frame.write(str(path))


def _capture(
    tmp: Path,
    eye: tuple[float, float, float],
    target: tuple[float, float],
    camera: str,
    mask: np.ndarray,
    rgb: np.ndarray,
    *,
    labels: dict[str, int] | None = None,
) -> Path:
    view = _look_at(np.array(eye), np.array([target[0], 0.0, target[1]]))
    proj = _perspective(40.0, W / H)
    capture = tmp / "capture"
    (capture / "canonical").mkdir(parents=True)
    stem = f"canonical/{camera}_t00"
    Image.fromarray(mask, mode="L").save(capture / f"{stem}_mask.png")
    _write_exr(capture / f"{stem}.exr", rgb)
    (capture / f"{stem}.png").write_bytes(b"png")
    sample = {
        "kind": "canonical",
        "camera": camera,
        "step": 0,
        "t": 0.0,
        "file": f"{stem}.png",
        "exr": f"{stem}.exr",
        "mask": f"{stem}_mask.png",
        "exposure_ev": 0.0,
        "width": W,
        "height": H,
        "world_to_camera": view.flatten().tolist(),
        "projection": proj.flatten().tolist(),
    }
    frames = {"samples": [sample], "mask_labels": labels or MASK_LABELS, "problems": []}
    (capture / "frames.json").write_text(json.dumps(frames))
    return capture


def _goal_region_mask(eye: tuple[float, float, float], target: tuple[float, float]) -> np.ndarray:
    """The pixels of the goal region (13..15 x 13..15) as the camera sees it, drawn with the verifier's projection."""
    from scenelab.verify_v2.capture_frames import _polygon_mask

    view = _look_at(np.array(eye), np.array([target[0], 0.0, target[1]]))
    poly = _to_pixels(
        np.array([(13.0, 13.0), (15.0, 13.0), (15.0, 15.0), (13.0, 15.0)]),
        view,
        _perspective(40.0, W / H),
        W,
        H,
        0.05,
    )
    return _polygon_mask(poly, W, H)


EYE, AIM = (1.0, 6.0, 8.0), (14.0, 14.0)  # the reference yard's yard_fixed


def test_the_readers_return_rows_from_the_top(tmp_path: Path) -> None:
    mask = np.zeros((H, W), np.uint8)
    mask[:10, :] = WALL  # the top rows
    rgb = np.zeros((H, W, 3), np.float32)
    rgb[:10, :, :] = 2.0  # HDR: above 1
    capture = _capture(tmp_path, EYE, AIM, "yard_fixed", mask, rgb)
    [frame] = canonical_frames(capture)
    assert frame.label == "yard_fixed_t0" and frame.exposure_ev == 0.0
    assert frame.exr is not None and frame.mask is not None
    assert (read_mask(frame.mask)[:10] == WALL).all() and (read_mask(frame.mask)[10:] == 0).all()
    exr = read_exr(frame.exr)
    assert exr.shape == (H, W, 3) and exr.dtype == np.float32
    assert luminance(exr)[0, 0] == pytest.approx(2.0) and luminance(exr)[-1, -1] == 0.0


def test_label_stats_count_and_box_each_label() -> None:
    mask = np.zeros((4, 6), np.uint8)
    mask[1:3, 2:5] = ROBOT
    stats = label_stats(mask)
    assert stats["robot"] == {"pixels": 6, "share": 0.25, "bbox": [2, 1, 4, 2]}
    assert stats["none"]["pixels"] == 18 and "floor" not in stats


def test_mask_stats_report_the_robot_and_refuse_a_foreign_label_table(tmp_path: Path) -> None:
    mask = np.full((H, W), FLOOR, np.uint8)
    mask[50:60, 0:20] = ROBOT  # at the left border: cropped
    capture = _capture(tmp_path, EYE, AIM, "yard_fixed", mask, np.zeros((H, W, 3), np.float32))
    stats = mask_stats(capture, "yard_fixed_t0")
    assert stats["robot"] == {"visible": True, "pixels": 200, "touches_border": True}
    assert stats["labels"]["floor"]["pixels"] == W * H - 200
    assert "no canonical frame" in mask_stats(capture, "gate_fixed_t0")["error"]
    assert "no capture" in mask_stats(tmp_path / "nothing", "yard_fixed_t0")["error"]
    other = _capture(
        tmp_path / "other",
        EYE,
        AIM,
        "yard_fixed",
        mask,
        np.zeros((H, W, 3), np.float32),
        labels={**MASK_LABELS, "robot": 9},
    )
    assert index_problems(json.loads((other / "frames.json").read_text()))
    assert "differ" in mask_stats(other, "yard_fixed_t0")["error"]


def test_a_fixed_camera_is_aimed_at_the_region_whose_centre_it_looks_at(tmp_path: Path) -> None:
    mask = np.full((H, W), FLOOR, np.uint8)
    capture = _capture(tmp_path, EYE, AIM, "yard_fixed", mask, np.zeros((H, W, 3), np.float32))
    [frame] = canonical_frames(capture)
    region = aimed_region(frame, GOAL)
    assert region is not None and region[0] == "goal_region"
    assert region[1] == [(13.0, 13.0), (15.0, 13.0), (15.0, 15.0), (13.0, 15.0)]


def test_view_regions_measure_what_hides_the_aimed_at_region(tmp_path: Path) -> None:
    inside = _goal_region_mask(EYE, AIM)
    assert inside.sum() > 200
    mask = np.full((H, W), FLOOR, np.uint8)
    rows = np.nonzero(inside.any(axis=1))[0]
    hidden = inside & (np.arange(H)[:, None] <= rows.min() + (rows.max() - rows.min()) // 2)
    mask[hidden] = WALL  # a wall hides the far half of the goal region
    mask[inside & ~hidden] = FLOOR
    rgb = np.full((H, W, 3), 0.25, np.float32)
    capture = _capture(tmp_path, EYE, AIM, "yard_fixed", mask, rgb)
    [entry] = view_regions(capture, GOAL)
    assert entry["region"] == "goal_region" and entry["region_px"] == int(inside.sum())
    assert entry["wall_share"] == pytest.approx(hidden.sum() / inside.sum(), abs=1e-6)
    assert entry["seen_share"] == pytest.approx(1 - entry["wall_share"], abs=1e-6)
    assert entry["floor_median_luminance"] == pytest.approx(0.25, abs=1e-3)
    assert entry["robot_px"] == 0


def test_view_regions_skip_a_camera_the_goal_does_not_require(tmp_path: Path) -> None:
    goal = GoalSpec.model_validate(
        {**json.loads(GOAL.model_dump_json()), "required_views": ["chase"]}
    )
    mask = np.full((H, W), FLOOR, np.uint8)
    capture = _capture(tmp_path, EYE, AIM, "yard_fixed", mask, np.zeros((H, W, 3), np.float32))
    assert view_regions(capture, goal) == []


# --- the required-view rule proposed for operator bundle item 5 ---------------------------------------------------
def _only(*views: str) -> GoalSpec:
    return GoalSpec.model_validate(
        {**json.loads(GOAL.model_dump_json()), "required_views": list(views)}
    )


def _chase_capture(tmp: Path, robot_px: list[int]) -> Path:
    """Three chase frames (t = 0, 10, 20 s) over floor, with a robot block of the given pixel count in each."""
    view = _look_at(np.array(EYE), np.array([AIM[0], 0.0, AIM[1]]))
    capture = tmp / "capture"
    (capture / "canonical").mkdir(parents=True)
    samples = []
    for t, px in zip((0, 10, 20), robot_px, strict=True):
        mask = np.full((H, W), FLOOR, np.uint8)
        mask.reshape(-1)[:px] = ROBOT
        stem = f"canonical/chase_t{t:02d}"
        Image.fromarray(mask, mode="L").save(capture / f"{stem}_mask.png")
        (capture / f"{stem}.png").write_bytes(b"png")
        samples.append(
            {
                "kind": "canonical",
                "camera": "chase",
                "t": float(t),
                "file": f"{stem}.png",
                "mask": f"{stem}_mask.png",
                "width": W,
                "height": H,
                "world_to_camera": view.flatten().tolist(),
                "projection": _perspective(40.0, W / H).flatten().tolist(),
            }
        )
    frames = {"samples": samples, "mask_labels": MASK_LABELS, "problems": []}
    (capture / "frames.json").write_text(json.dumps(frames))
    return capture


def test_the_required_view_rule_is_enforced_with_its_registry_thresholds(tmp_path: Path) -> None:
    # DEC-57: H.required_views takes the rule's verdict, with the thresholds of its registry entry
    assert RequiredViewRule(200, 0.25, 1000, 2) == REQUIRED_VIEW_RULE_V1
    mask = np.full((H, W), WALL, np.uint8)  # every pixel a wall: the rule fails this view
    capture = _capture(tmp_path, EYE, AIM, "yard_fixed", mask, np.zeros((H, W, 3), np.float32))
    assert not required_views_verdict(capture, _only("yard_fixed"))["passed"]
    assert required_views_ok(capture, _only("yard_fixed")) is False


def test_a_fixed_view_fails_when_walls_hide_its_aimed_at_region(tmp_path: Path) -> None:
    inside = _goal_region_mask(EYE, AIM)
    rgb = np.full((H, W, 3), 0.25, np.float32)
    seen = np.full((H, W), FLOOR, np.uint8)
    ok = required_views_verdict(
        _capture(tmp_path / "a", EYE, AIM, "yard_fixed", seen, rgb), _only("yard_fixed")
    )
    assert ok["passed"] and ok["views"]["yard_fixed"]["seen_share"] == 1.0
    assert ok["views"]["yard_fixed"]["surface_median_luminance"] == pytest.approx(0.25, abs=1e-3)
    walled = np.full((H, W), FLOOR, np.uint8)
    walled[inside] = WALL  # CAL1 and D15: the narrowed door walls off the aimed-at region
    bad = required_views_verdict(
        _capture(tmp_path / "b", EYE, AIM, "yard_fixed", walled, rgb), _only("yard_fixed")
    )
    assert not bad["passed"] and bad["views"]["yard_fixed"]["wall_share"] == 1.0
    assert bad["reasons"] and bad["reasons"][0].startswith(
        "yard_fixed: 0.000 of the aimed-at region is seen"
    )
    # half hidden, as the reference apartment's doorway_fixed: passes the proposed 0.25, fails a stricter 0.6
    rows = np.nonzero(inside.any(axis=1))[0]
    half = inside & (np.arange(H)[:, None] <= rows.min() + (rows.max() - rows.min()) // 2)
    jamb = np.full((H, W), FLOOR, np.uint8)
    jamb[half] = WALL
    capture = _capture(tmp_path / "c", EYE, AIM, "yard_fixed", jamb, rgb)
    assert required_views_verdict(capture, _only("yard_fixed"))["passed"]
    assert not required_views_verdict(
        capture, _only("yard_fixed"), RequiredViewRule(min_seen_share=0.6)
    )["passed"]


def test_a_missing_required_frame_fails_its_view(tmp_path: Path) -> None:
    mask = np.full((H, W), FLOOR, np.uint8)
    capture = _capture(tmp_path, EYE, AIM, "yard_fixed", mask, np.zeros((H, W, 3), np.float32))
    verdict = required_views_verdict(capture, _only("yard_fixed", "gate_fixed"))
    assert (
        not verdict["passed"]
        and verdict["views"]["gate_fixed"]["reason"] == "no t = 0 frame with a label mask"
    )
    assert not required_views_verdict(tmp_path / "nothing", _only("yard_fixed"))["passed"]


def test_the_chase_rig_must_show_the_robot_in_two_of_three_frames(tmp_path: Path) -> None:
    px = REQUIRED_VIEW_RULE_V1.chase_min_robot_px
    hidden_at_spawn = required_views_verdict(
        _chase_capture(tmp_path / "a", [0, px, px + 500]), _only("chase")
    )
    assert hidden_at_spawn[
        "passed"
    ]  # the store-route variant: a static object hides the robot at t = 0 only
    assert hidden_at_spawn["views"]["chase"]["robot_px"] == [0, px, px + 500]
    lost = required_views_verdict(_chase_capture(tmp_path / "b", [px, px - 1, 0]), _only("chase"))
    assert not lost["passed"] and lost["views"]["chase"]["frames_showing_robot"] == 1


def test_a_camera_below_the_floor_has_no_aim_point(tmp_path: Path) -> None:
    mask = np.full((H, W), FLOOR, np.uint8)
    below = (1.0, -15.8, 8.0)  # CAL3's chase rig, following a robot that fell through the floor
    capture = _capture(
        tmp_path, below, (14.0, 14.0), "yard_fixed", mask, np.zeros((H, W, 3), np.float32)
    )
    index = json.loads((capture / "frames.json").read_text())
    down = _look_at(np.array(below), np.array([14.0, -20.0, 14.0]))  # pitched down, as CAL3's rig
    index["samples"][0]["world_to_camera"] = down.flatten().tolist()
    (capture / "frames.json").write_text(json.dumps(index))
    [frame] = canonical_frames(capture)
    assert -frame.view[2, 1] < 0  # it looks down: only the floor being behind it can return None
    assert _aim_point(frame) is None and aimed_region(frame, GOAL) is None
    verdict = required_views_verdict(capture, _only("yard_fixed"))
    assert not verdict["passed"]
    assert (
        verdict["views"]["yard_fixed"]["reason"]
        == "the camera's optical axis does not meet the floor"
    )
