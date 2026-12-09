"""video.wp10_rings: the rings of Lane D addendum 6, section 2 (PM R292; plan ``2026-11-12-wp10-frames`` Task 16) with the
radius rule of addendum 6a (Task 20): a telemetry-sized actor's R is the largest part spread over all 750 capture times.

Nothing here launches Unity or writes under /mnt/cold: the fake deliverable, evidence directory (build manifest and
telemetry written by this module) and plan are tmp dirs, ``VIDEO_ROOT`` is a tmp dir. One real delivered run (s31, a
humanoid) is READ (only) where it exists: its unringed deliverable (``renders-raw-unringed/<id>`` once ``batch`` has run
on /mnt/cold, else ``renders-raw/<id>`` while that is still unringed; skipped when neither is), its plan entry and its
archived manifest and telemetry.
"""

import csv
import hashlib
import io
import json
import math
import os
import struct
import sys
from decimal import Decimal
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("PIL")

from PIL import Image  # noqa: E402

from video import preflight, wp10_rings as wr  # noqa: E402
from video.wp10_render import SEALED_WORDS, capture_time, deliverable_images, deliverable_names  # noqa: E402

REAL_RUN = "s31-cb4c3a0f1b89306db2ce"
REAL_LIVE = Path("/mnt/cold/scenelab-isarc27/v4/wp10/renders-raw") / REAL_RUN
REAL_ASIDE = Path("/mnt/cold/scenelab-isarc27/v4/wp10/renders-raw-unringed") / REAL_RUN
REAL_PLAN = Path("/mnt/cold/scenelab-isarc27/video/raw/wp10/plan.json")


def real_unringed():
    """The unringed s31 deliverable: the aside copy when it is there (after ``batch``), else the live one while it has no
    ``screen_marks``; None when there is none (the real tests then skip, they never fail for a ringed live run)."""
    for path in (REAL_ASIDE, REAL_LIVE):
        if (path / "frames.json").is_file():
            return None if wr.has_screen_marks(path) else path
    return None


REAL_SOURCE = real_unringed()
SEALED_EVIDENCE_FILES = (
    "safety_events.jsonl", "metrics.json", "summary.json", "playmode-results.xml", "playmode.log",
    "humanoid_audit_summary.json", "results.json",
)  # fmt: skip

# --- the audit hook: every file a test opens for reading while ``OPENED`` is recording ------------------
OPENED: list[str] = []
_RECORDING = [False]


def _audit(event, args):
    if not _RECORDING[0] or event != "open" or not args or not isinstance(args[0], (str, bytes, Path)):
        return
    path, mode, flags = (list(args) + [None, None])[:3]
    if isinstance(mode, str):
        reading = not set(mode) & set("wax+")
    else:
        reading = isinstance(flags, int) and flags & os.O_ACCMODE == os.O_RDONLY
    name = os.fsdecode(path)
    if reading and not name.endswith((".py", ".pyc", ".so", ".pth")):
        OPENED.append(name)


sys.addaudithook(_audit)


@pytest.fixture
def opened():
    OPENED.clear()
    _RECORDING[0] = True
    yield OPENED
    _RECORDING[0] = False


# --- a camera like the real top camera (frames.json top_camera), a small image ---------------------------
TOP = {
    "position": [0.0, 10.0, 0.0],
    "rotation": [0.5, -0.5, 0.5, 0.5],
    "image_right_axis": "+z",
    "image_up_axis": "-x",
}
W, H = 320, 180
F = (H / 2) / math.tan(math.radians(20))  # 247.27 px: ground scale F / 10 = 24.7 px per metre


def camera(size=(W, H), **over):
    return wr.camera_from_record({**TOP, **over}, list(size))


# --- projection ------------------------------------------------------------------------------------------
def test_f_px_is_360_over_tan_20_degrees_for_the_real_frame():
    cam = wr.camera_from_record(TOP, [1280, 720])
    assert cam.f_px == pytest.approx(360 / math.tan(math.radians(20)), rel=1e-15)
    assert cam.f_px == pytest.approx(989.0918710036641, rel=1e-12)


def test_top_camera_axes_are_the_recorded_ones():
    cam = camera()
    assert (cam.right, cam.up) == ("+z", "-x")  # q = (0.5, -0.5, 0.5, 0.5): right +z, up -x, looking down
    r = cam.matrix
    assert [r[i][2] for i in range(3)] == pytest.approx([0, -1, 0])  # local +z (the view direction) is world -y
    # a recorded axis the rotation does not give is refused, for each of the two
    with pytest.raises(wr.RingError, match="image right"):
        camera(image_right_axis="+x")
    with pytest.raises(wr.RingError, match="image right"):
        camera(image_up_axis="+x")
    # a non-unit quaternion is the same rotation
    assert np.allclose(camera(rotation=[1.0, -1.0, 1.0, 1.0]).matrix, cam.matrix, atol=1e-12)


def test_known_points_project_to_known_pixels():
    cam = camera()
    f = cam.f_px
    assert cam.project((0, 0, 0)) == pytest.approx((W / 2, H / 2))  # straight below: the image centre
    assert cam.project((0, 5, 0)) == pytest.approx((W / 2, H / 2))  # below the camera at any depth
    assert cam.project((0, 0, 1)) == pytest.approx((W / 2 + f / 10, H / 2))  # +z is image right
    assert cam.project((-1, 0, 0)) == pytest.approx((W / 2, H / 2 - f / 10))  # -x is image up (v goes down)
    assert cam.project((1, 0, 0)) == pytest.approx((W / 2, H / 2 + f / 10))
    # nearer to the camera: depth 5, one metre right and one up
    assert cam.project((-1, 5, 1)) == pytest.approx((W / 2 + f / 5, H / 2 - f / 5))
    # the ground scale: one metre on the ground is f / (P.y - 0) pixels
    assert cam.ground_px_per_m == pytest.approx(f / 10)
    assert cam.project((0, 0, 1))[0] - cam.project((0, 0, 0))[0] == pytest.approx(cam.ground_px_per_m)


def test_projection_of_other_orientations():
    f = (720 / 2) / math.tan(math.radians(20))
    identity = wr.Camera((1.0, 2.0, 3.0), (0.0, 0.0, 0.0, 1.0), 1280, 720)  # looks along +z, right +x, up +y
    assert identity.project((3.0, 3.0, 7.0)) == pytest.approx((640 + f * 2 / 4, 360 - f * 1 / 4))
    s = math.sqrt(0.5)
    yaw = wr.Camera((0.0, 0.0, 0.0), (0.0, s, 0.0, s), 1280, 720)  # +90 degrees about y: looks along +x, right -z
    assert (yaw.right, yaw.up) == ("-z", "+y")
    assert yaw.project((5.0, 0.0, -1.0)) == pytest.approx((640 + f / 5, 360))
    assert yaw.project((5.0, 2.0, 0.0)) == pytest.approx((640, 360 - f * 2 / 5))


def test_a_point_behind_the_camera_is_refused():
    with pytest.raises(wr.RingError, match="not in front"):
        camera().project((0, 20, 0))  # above the camera at y = 10
    with pytest.raises(wr.RingError, match="not in front"):
        camera().project((0, 10, 0))  # at its depth 0


def test_bad_camera_records_are_refused():
    for bad in ({"position": [0, 10]}, {"rotation": [0, 0, 0, 0]}, {"position": [0, math.inf, 0]}):
        with pytest.raises(wr.RingError):
            camera(**bad)
    with pytest.raises(wr.RingError):
        wr.camera_from_record(TOP, [0, 180])
    with pytest.raises(wr.RingError):
        wr.camera_from_record({"position": [0, 1, 0]}, [W, H])  # no rotation
    with pytest.raises(wr.RingError, match="above the ground"):
        camera(position=[0.0, 0.0, 0.0]).ground_px_per_m  # noqa: B018


# --- the radius -----------------------------------------------------------------------------------------
def test_radius_from_the_collider_uses_x_and_z_not_y():
    ring = wr.ring_radius(wr.Actor("car", (3.0, 9.0, 1.0)), None, 10.0)
    assert (ring.R_m, ring.R_source) == (1.5, "collider_size_m")  # 0.5 x max(3, 1), the height 9 does not count
    assert ring.r_m == pytest.approx(1.9)
    assert ring.r_px == 19
    car = wr.ring_radius(wr.Actor("car", (1.8, 1.0, 4.2)), None, 30.0)
    assert car.R_m == pytest.approx(2.1) and car.r_m == pytest.approx(2.5) and car.r_px == 75


def test_radius_from_the_telemetry_is_the_largest_horizontal_distance_plus_15_cm():
    # parts at (1, 0) and (-1, 0) in x, z: the mean is (0, 0); the heights are not in it
    ring = wr.ring_radius(wr.Actor("humanoid", None), {0: [(1.0, 0.0), (-1.0, 0.0)]}, 20.0)
    assert (ring.R_m, ring.R_source) == (pytest.approx(1.15), "telemetry")
    assert ring.r_m == pytest.approx(1.55) and ring.r_px == 31
    # an off-centre part sets the maximum: mean (1, 1); distances 0, 0, sqrt(2) ... the farthest wins
    ring = wr.ring_radius(wr.Actor("pedestrian", None), {0: [(0.0, 0.0), (1.0, 1.0), (2.0, 2.0)]}, 10.0)
    assert ring.R_m == pytest.approx(math.sqrt(2) + 0.15)
    with pytest.raises(wr.RingError):
        wr.ring_radius(wr.Actor("humanoid", None), {}, 10.0)
    with pytest.raises(wr.RingError):
        wr.ring_radius(wr.Actor("humanoid", None), None, 10.0)
    with pytest.raises(wr.RingError, match=r"humanoid: no telemetry part at capture index 7"):
        wr.ring_radius(wr.Actor("humanoid", None), {0: [(0.0, 0.0)], 7: []}, 10.0)


def frame_with_spread(spread):
    """Two parts ``spread`` m either side of a common (x, z): the spread of the frame is exactly ``spread``."""
    return [(1.0 - spread, 2.0), (1.0 + spread, 2.0)]


def test_radius_is_the_largest_spread_over_all_the_frames_not_the_first_one():  # addendum 6a, 2
    frames = {k: frame_with_spread(0.25) for k in range(750)}
    frames[0] = frame_with_spread(0.2)  # the old rule (k = 0 alone): R = 0.35
    frames[137] = frame_with_spread(0.9)  # a hand thrown out: the largest of the episode
    frames[600] = frame_with_spread(0.5)
    ring = wr.ring_radius(wr.Actor("humanoid", None), frames, 20.0)
    assert ring.R_source == "telemetry" and ring.R_frame_k == 137
    assert ring.R_m == pytest.approx(0.9 + 0.15) and ring.r_m == pytest.approx(0.9 + 0.15 + 0.4)
    assert ring.r_px == round(1.45 * 20) == 29
    old = wr.ring_radius(wr.Actor("humanoid", None), {0: frames[0]}, 20.0)  # what the old rule gave
    assert old.R_m == pytest.approx(0.35) and old.R_frame_k == 0 and ring.R_m > old.R_m
    # the last capture time counts too, and so does a maximum in the first frame
    last = {**frames, 749: frame_with_spread(1.3)}
    assert wr.ring_radius(wr.Actor("humanoid", None), last, 20.0).R_frame_k == 749
    first = {**frames, 0: frame_with_spread(1.3)}
    assert wr.ring_radius(wr.Actor("humanoid", None), first, 20.0).R_frame_k == 0
    # the frames are taken in k order whatever the mapping's own order is
    shuffled = dict(reversed(list(frames.items())))
    assert wr.ring_radius(wr.Actor("humanoid", None), shuffled, 20.0) == ring


def test_the_largest_spread_is_the_distance_from_the_frames_own_mean():
    # the mean moves from frame to frame; only the spread about each frame's own mean counts (the walk is not a spread)
    walking = {k: [(0.1 * k, 5.0), (0.1 * k + 0.4, 5.0), (0.1 * k - 0.4, 5.0)] for k in range(0, 750, 50)}
    spread, k = wr.largest_spread(walking)
    assert spread == pytest.approx(0.4) and k in walking  # (the same spread every frame up to float noise)
    # three parts, one far: distances from the mean (1, 1) are 1.414, 0, 1.414: the largest is sqrt(2)
    assert wr.parts_spread([(0.0, 0.0), (1.0, 1.0), (2.0, 2.0)]) == pytest.approx(math.sqrt(2))
    assert wr.parts_spread([(3.0, -4.0)]) == 0.0  # one part is its own mean


def test_the_frame_of_a_tie_is_the_first_one_and_a_collider_actor_has_no_frame():
    frames = {k: frame_with_spread(0.25) for k in (3, 9, 400)}
    frames[500] = frame_with_spread(0.6)
    frames[501] = frame_with_spread(0.6)  # exactly the same float: the first k keeps the record
    assert wr.ring_radius(wr.Actor("humanoid", None), frames, 20.0).R_frame_k == 500
    flat = {k: frame_with_spread(0.25) for k in (9, 3, 400)}
    assert wr.ring_radius(wr.Actor("humanoid", None), flat, 20.0).R_frame_k == 3
    car = wr.ring_radius(wr.Actor("car", (1.8, 1.0, 4.2)), frames, 30.0)  # the frames are not looked at
    assert car.R_frame_k is None and car.R_source == "collider_size_m" and car.R_m == pytest.approx(2.1)
    assert wr.ring_radius(wr.Actor("car", (1.8, 1.0, 4.2)), None, 30.0) == car
    assert car.record() == {"body_id": "car", "R_m": car.R_m, "R_source": "collider_size_m", "R_frame_k": None,
                            "r_m": car.r_m, "r_px": car.r_px}  # fmt: skip


def test_radius_is_at_least_30_cm_and_the_ring_at_least_14_px():
    small = wr.ring_radius(wr.Actor("ball", (0.2, 0.2, 0.2)), None, 100.0)
    assert small.R_m == 0.3 and small.r_m == pytest.approx(0.7) and small.r_px == 70  # R = 0.1 -> 0.3
    single = wr.ring_radius(wr.Actor("ball", None), {k: [(4.0, 4.0)] for k in range(750)}, 100.0)
    assert single.R_m == 0.3 and single.R_source == "telemetry"  # one part: 0 + 0.15 -> 0.3
    assert single.R_frame_k == 0  # the spread is 0 in every frame: the first k; the floor is what sets R
    slim = wr.ring_radius(wr.Actor("ball", None), {0: frame_with_spread(0.1), 5: frame_with_spread(0.14)}, 100.0)
    assert slim.R_m == 0.3 and slim.R_frame_k == 5  # 0.14 + 0.15 = 0.29 < 0.3
    just = wr.ring_radius(wr.Actor("ball", None), {0: frame_with_spread(0.1), 5: frame_with_spread(0.16)}, 100.0)
    assert just.R_m == pytest.approx(0.31) and just.R_frame_k == 5  # the largest spread lifts it over the floor
    tiny = wr.ring_radius(wr.Actor("ball", (0.2, 0.2, 0.2)), None, 1.0)
    assert tiny.r_px == 14  # 0.7 px rounds to 1, the floor is 14
    assert wr.ring_radius(wr.Actor("ball", (0.2, 0.2, 0.2)), None, 20.0).r_px == 14  # 14.0 exactly
    assert wr.ring_radius(wr.Actor("ball", (0.2, 0.2, 0.2)), None, 21.0).r_px == 15  # 14.7 rounds up


def test_pixel_radius_rounds_half_up():
    ring = wr.ring_radius(wr.Actor("car", (1.0, 1.0, 1.0)), None, 25.0)  # r_m = 0.9; 0.9 x 25 = 22.5
    assert ring.r_px == 23  # not 22 (banker's rounding)
    assert [wr.round_half_up(x) for x in (0.5, 1.5, 2.5, 2.4, 2.6)] == [1, 2, 3, 2, 3]


# --- the actors of a manifest -----------------------------------------------------------------------------
def body(id_, collection="actors", role="dynamic_actor", **extra):
    return {"id": id_, "collection": collection, "role": role, **extra}


def test_only_collection_actors_with_role_dynamic_actor_get_a_ring():
    manifest = {
        "bodies": [
            body("ground", "shell", "support", collider_size_m=[80.0, 0.1, 80.0]),
            body("pick_box", "actors", "dynamic", collider_size_m=[0.3, 0.3, 0.3]),  # a prop: role dynamic
            body("wall", "actors", "static"),
            body("hazard_0", "hazards", "cliff"),
            body("crate", "props", "dynamic_actor"),  # right role, wrong collection
            body("jackal", collider_size_m=[0.31, 0.184, 0.42]),
            body("car", collider_size_m=[1.8, 1.0, 4.2]),
            body("humanoid"),
            {"id": "no_keys"},
        ],
        "control_bodies": [body("control_car")],  # not `bodies`
    }
    actors = wr.manifest_actors(manifest)
    assert [a.body_id for a in actors] == ["car", "humanoid", "jackal"]  # body-id order
    assert [a.collider_size_m for a in actors][1] is None
    assert actors[0].collider_size_m == (1.8, 1.0, 4.2)


def test_manifest_problems_are_refused():
    for bad in (
        {},
        {"bodies": "x"},
        {"bodies": [body("a"), body("a")]},
        {"bodies": [body(None)]},
        {"bodies": [body("a", collider_size_m=[1, 2])]},
        {"bodies": [body("a", collider_size_m=[1, "x", 3])]},
    ):
        with pytest.raises(wr.RingError):
            wr.manifest_actors(bad)
    assert wr.manifest_actors({"bodies": []}) == []


# --- drawing --------------------------------------------------------------------------------------------
def reference(h, w, u, v, r):
    """The rule written out pixel by pixel."""
    image = np.full((h, w, 3), 50, dtype=np.uint8)
    for j in range(h):
        for i in range(w):
            dx, dy = i + 0.5 - u, j + 0.5 - v
            off = abs(math.sqrt(dx * dx + dy * dy) - r)
            if off <= 1.5:
                image[j, i] = (255, 255, 255)
            elif off <= 2.5:
                image[j, i] = (0, 0, 0)
    return image


def test_ring_pixels_follow_the_rule():
    for u, v, r in ((20.5, 20.5, 8), (20.0, 20.0, 8), (17.3, 22.9, 14), (12.25, 9.75, 5)):
        image = np.full((40, 40, 3), 50, dtype=np.uint8)
        assert wr.draw_ring(image, u, v, r) is True
        assert (image == reference(40, 40, u, v, r)).all(), (u, v, r)
        colours = {tuple(p) for p in image.reshape(-1, 3)}
        assert colours == {(255, 255, 255), (0, 0, 0), (50, 50, 50)}  # no anti-aliasing, nothing else drawn


def test_ring_width_is_3_px_white_with_a_1_px_black_edge_each_side():
    image = np.full((41, 41, 3), 50, dtype=np.uint8)
    wr.draw_ring(image, 20.5, 20.5, 12)  # centred on the pixel (20, 20): the row 20 runs along a radius
    row = image[20, 20:, 0].tolist()  # 20 is the centre pixel, d = 0, 1, 2 ...
    assert [i for i, c in enumerate(row) if c == 255] == [11, 12, 13]  # d = 11, 12, 13: three white pixels
    assert [i for i, c in enumerate(row) if c == 0] == [10, 14]  # one black pixel each side
    assert row[:10] == [50] * 10 and row[15:] == [50] * (len(row) - 15)  # inside and outside untouched
    assert (image[20, :21, 0][::-1][:21] == image[20, 20:, 0][:21]).all()  # symmetric about the centre pixel


def test_the_edges_are_inclusive():
    image = np.full((41, 41, 3), 50, dtype=np.uint8)
    wr.draw_ring(image, 20.0, 20.5, 10)  # pixel centres on row 20 at distance 0.5, 1.5, ...: d - r = +-1.5, +-2.5
    assert tuple(image[20, 29]) == (255, 255, 255)  # d = 9.5: |d - 10| = 0.5 ... ring white
    assert tuple(image[20, 31]) == (255, 255, 255)  # d = 11.5: |d - r| = 1.5, white (<= 1.5)
    assert tuple(image[20, 32]) == (0, 0, 0)  # d = 12.5: 2.5, black (<= 2.5)
    assert tuple(image[20, 33]) == (50, 50, 50)  # d = 13.5: 3.5 untouched
    assert tuple(image[20, 8]) == (255, 255, 255)  # d = 11.5 on the other side
    assert tuple(image[20, 7]) == (0, 0, 0)  # d = 12.5
    assert tuple(image[20, 6]) == (50, 50, 50)
    # inner side: d = 8.5 (|d - r| = 1.5) white, d = 7.5 (2.5) black, d = 6.5 untouched
    assert tuple(image[20, 28]) == (255, 255, 255) and tuple(image[20, 27]) == (0, 0, 0) and tuple(image[20, 26]) == (50, 50, 50)


def test_a_ring_partly_outside_is_clipped_and_one_wholly_outside_is_not_drawn():
    image = np.full((20, 30, 3), 50, dtype=np.uint8)
    assert wr.draw_ring(image, -10.0, 10.0, 14) is True  # its right part crosses the left edge
    assert (image == reference(20, 30, -10.0, 10.0, 14)).all()
    assert (image != 50).any()
    outside = np.full((20, 30, 3), 50, dtype=np.uint8)
    for u, v, r in ((-50.0, 10.0, 14), (15.0, 100.0, 14), (200.0, -200.0, 20)):
        assert wr.draw_ring(outside, u, v, r) is False
        assert (outside == 50).all()
    # the image wholly inside the ring (no ring pixel on it) is off the frame too
    assert wr.draw_ring(outside, 15.0, 10.0, 200) is False
    assert (outside == 50).all()
    # the outline of a ring that reaches the image only with its black edge still counts as drawn
    edge = np.full((20, 30, 3), 50, dtype=np.uint8)
    assert wr.draw_ring(edge, -15.9, 10.0, 14) is True  # only its black edge reaches column 0 (|d - r| = 2.41)
    assert (edge == reference(20, 30, -15.9, 10.0, 14)).all() and (edge == 0).all(axis=2).any() and not (edge == 255).any()
    gone = np.full((20, 30, 3), 50, dtype=np.uint8)
    assert wr.draw_ring(gone, -16.0, 10.0, 14) is False  # column 0 is at |d - r| = 2.51: not one pixel of it


def test_alpha_is_kept_and_set_to_255_on_the_ring():
    image = np.full((40, 40, 4), 50, dtype=np.uint8)
    image[..., 3] = 200
    wr.draw_ring(image, 20.5, 20.5, 8)
    ring = reference(40, 40, 20.5, 20.5, 8)
    touched = (ring != 50).any(axis=2)
    assert (image[..., :3][touched] == ring[touched]).all()
    assert (image[..., 3][touched] == 255).all() and (image[..., 3][~touched] == 200).all()
    assert (image[..., :3][~touched] == 50).all()


def test_rings_are_drawn_in_the_order_given():
    a = np.full((60, 60, 3), 50, dtype=np.uint8)
    b = a.copy()
    rings = [(28.5, 30.5, 10), (36.5, 30.5, 10)]  # they cross
    assert wr.draw_rings(a, rings) == [True, True]
    wr.draw_rings(b, rings[::-1])
    assert not (a == b).all()  # the later ring paints over the earlier one
    # in a: the second ring is on top, so its white pixels are all white
    only_second = np.full((60, 60, 3), 50, dtype=np.uint8)
    wr.draw_ring(only_second, 36.5, 30.5, 10)
    white = (only_second == 255).all(axis=2)
    assert (a[white] == 255).all()
    only_first = np.full((60, 60, 3), 50, dtype=np.uint8)
    wr.draw_ring(only_first, 28.5, 30.5, 10)
    white = (only_first == 255).all(axis=2)
    assert (b[white] == 255).all()


# --- the PNG ----------------------------------------------------------------------------------------------
def chunk_types(data):
    out, pos = [], 8
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        out.append(data[pos + 4 : pos + 8].decode("ascii"))
        pos += 12 + length
    return out


def test_png_bytes_are_deterministic_and_carry_no_metadata():
    rng = np.random.default_rng(1)
    for channels in (3, 4):
        pixels = rng.integers(0, 256, size=(24, 32, channels), dtype=np.uint8)
        first, second = wr.png_bytes(pixels), wr.png_bytes(pixels.copy())
        assert first == second
        assert set(chunk_types(first)) == {"IHDR", "IDAT", "IEND"}
        assert (np.asarray(Image.open(io.BytesIO(first))) == pixels).all()
        assert Image.open(io.BytesIO(first)).mode == ("RGB" if channels == 3 else "RGBA")


def test_read_png_refuses_other_modes_and_junk(tmp_path):
    Image.new("L", (4, 4)).save(tmp_path / "gray.png")
    Image.new("P", (4, 4)).save(tmp_path / "pal.png")
    (tmp_path / "junk.png").write_bytes(b"not a png")
    for name in ("gray.png", "pal.png", "junk.png", "missing.png"):
        with pytest.raises(wr.RingError):
            wr.read_png(tmp_path / name)


# --- a fake world: an evidence directory, an unringed deliverable, a plan -------------------------------
KS_CLIP = [1, 2, 3, 4, 5]
K_FIRST, K_TSTAR = 0, 3
ALL_K = range(0, 750)  # the telemetry has every capture time (the radius needs all 750 now)
K_WIDE = 600  # the capture index where the fake humanoid's parts are farthest apart (not a picture's index)
SIZE = (W, H)


def humanoid_parts(k):
    """Two parts around a centre moving +z by 0.4 m per capture step from z = -1; at (0.4, 0.3) / (-0.4, -0.3) from
    the horizontal centre (x = -0.5), so the spread is 0.5; at ``K_WIDE`` they are twice as far apart (spread 1.0); heights
    0.2 and 0.6 (mean 0.4). The telemetry radius is 1.0 + 0.15 (k = 0 alone would give 0.5 + 0.15)."""
    z = -1.0 + 0.4 * k
    s = 2.0 if k == K_WIDE else 1.0
    return {"pelvis": (-0.5 + 0.4 * s, 0.2, z + 0.3 * s), "head": (-0.5 - 0.4 * s, 0.6, z - 0.3 * s)}


def car_parts(k):
    """One part (height 0.5 m: depth 9.5 m) moving +z by 1.5 m per capture step from z = 2: u = 160 + f z / 9.5 = 160 +
    26.03 z px, so the ring (17 px, 2.5 px edge) is on the image up to k = 3 (z = 6.5, u = 329: the centre outside, the
    ring clipped) and off it from k = 4 (z = 8, u = 368, the ring's left edge at 348 px)."""
    return {"body": (1.0, 0.5, 2.0 + 1.5 * k)}


def write_evidence(directory, *, actors=("humanoid", "car"), drop=None, duplicate=None, extra_files=True, ids=None):
    """build_manifest.json and telemetry/actors.csv (plus sealed files that must stay unread). ``drop``:
    (actor, part, k) without a row; ``duplicate``: (actor, part, k) listed twice."""
    directory.mkdir(parents=True)
    (directory / "telemetry").mkdir()
    ids = ids or {}
    bodies = [
        body("ground", "shell", "support", collider_size_m=[80.0, 0.1, 80.0]),
        body("pick_box", "actors", "dynamic", collider_size_m=[0.3, 0.3, 0.3]),
        body("hazard_0", "hazards", "cliff"),
    ]
    if "humanoid" in actors:
        bodies.append(body(ids.get("humanoid", "humanoid")))
    if "car" in actors:
        bodies.append(body(ids.get("car", "car"), collider_size_m=[0.4, 0.3, 0.6]))  # R = 0.3 (the minimum)
    (directory / "build_manifest.json").write_text(json.dumps({"bodies": bodies, "as_built": {}}), encoding="utf-8")
    with (directory / "telemetry" / "actors.csv").open("w", newline="", encoding="utf-8") as handle:
        out = csv.writer(handle)
        out.writerow(["frame", "t", "actor_id", "part_id", "role", "pose_x", "pose_y", "pose_z", "state"])
        out.writerow([0, "-0.04", "humanoid", "pelvis", "dynamic_actor", 9, 9, 9, "active"])  # a pre-roll row
        for k in ALL_K:
            t = format(capture_time(k).normalize(), "f")
            rows = []
            rows += [(ids.get("humanoid", "humanoid"), p, xyz) for p, xyz in humanoid_parts(k).items()] if "humanoid" in actors else []
            rows += [(ids.get("car", "car"), p, xyz) for p, xyz in car_parts(k).items()] if "car" in actors else []
            rows += [("pick_box", "box", (0.0, 0.1, 1.0)), ("ground", "pad", (0.0, -0.05, 0.0))]
            for actor, part, xyz in rows:
                if drop == (actor, part, k):
                    continue
                out.writerow([k, t, actor, part, "x", *xyz, "active"])
                if duplicate == (actor, part, k):
                    out.writerow([k, t, actor, part, "x", *xyz, "active"])
            out.writerow([k, format((capture_time(k) + Decimal("0.01")).normalize(), "f"), "humanoid", "pelvis", "x", 8, 8, 8, "a"])
    if extra_files:
        for name in SEALED_EVIDENCE_FILES:
            (directory / name).write_text("SEALED verdict pass outcome\n", encoding="utf-8")


def base_image(k, mode="RGBA"):
    rng = np.random.default_rng(100 + k)
    pixels = rng.integers(60, 160, size=(H, W, 4), dtype=np.uint8)
    pixels[..., 3] = 255
    return pixels if mode == "RGBA" else pixels[..., :3].copy()


def write_deliverable(directory, run_id, evidence_dir, *, clip=KS_CLIP, mode="RGBA", sealed_note=""):
    directory.mkdir(parents=True)
    (directory / "clip").mkdir()
    entry = {
        "run_id": run_id, "evidence_dir": str(evidence_dir), "top_first_index": K_FIRST, "tstar_index": K_TSTAR,
        "clip_indices": list(clip),
    }  # fmt: skip
    files = []
    for path, cam, k in deliverable_images(entry):
        pixels = base_image(k + (1000 if cam == "follow" else 0), mode)
        data = wr.png_bytes(pixels)
        (directory / path).write_bytes(data)
        files.append({
            "path": path, "camera": cam, "capture_index": k, "episode_time_s": float(capture_time(k)),
            "width": W, "height": H, "sha256": hashlib.sha256(data).hexdigest(),
        })  # fmt: skip
    frames = {
        "schema_version": "video-wp10-frames/v1", "run_id": run_id, "fps": 25, "size": [W, H],
        "rendering": "kinematic playback of the archived telemetry (actors.csv, rotations.csv); no physics",
        "limitations": "text " + sealed_note, "visual_overlays": [], "top_camera": dict(TOP), "files": files,
    }  # fmt: skip
    (directory / "frames.json").write_text(json.dumps(frames, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (directory / "replay_check.json").write_text('{"schema_version": "video-wp10-replay-check/v2"}\n', encoding="utf-8")
    return entry


class World:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.video = tmp_path / "video"
        self.video.mkdir()
        monkeypatch.setattr(preflight, "VIDEO_ROOT", str(self.video))
        self.deliver = tmp_path / "v4" / "wp10" / "renders-raw"
        self.unringed = tmp_path / "v4" / "wp10" / "renders-raw-unringed"
        self.deliver.mkdir(parents=True)
        self.staging = self.video / "wp10" / "rings-staging"
        self.plan = self.video / "plan.json"
        self.entries = []

    def add(self, run_id, **evidence):
        ev = self.tmp / "archive" / run_id / "evidence"
        write_evidence(ev, **evidence)
        entry = write_deliverable(self.deliver / run_id, run_id, ev)
        self.entries.append(entry)
        self.plan.write_text(json.dumps({"entries": self.entries}), encoding="utf-8")
        return entry


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def read_tree(directory):
    return {p.relative_to(directory).as_posix(): p.read_bytes() for p in sorted(directory.rglob("*")) if p.is_file()}


# --- the telemetry ----------------------------------------------------------------------------------------
def test_telemetry_centre_is_the_mean_of_all_parts_at_the_row_whose_t_equals_t_k(tmp_path):
    write_evidence(tmp_path / "ev")
    tel = wr.Telemetry(tmp_path / "ev" / "telemetry" / "actors.csv", ["humanoid", "car"])
    for k in (0, 3, 11):
        z = -1.0 + 0.4 * k
        assert tel.centre("humanoid", k) == pytest.approx((-0.5, 0.4, z))  # not the 8, 8, 8 row at t_k + 0.01
    assert tel.centre("car", 4) == pytest.approx((1.0, 0.5, 8.0))
    assert tel.parts("humanoid") == ["head", "pelvis"]
    first = tel.all_xz("humanoid")
    assert sorted(first) == list(range(750))  # every capture time, k = 0..749
    assert np.allclose(first[0], [(-0.9, -1.3), (-0.1, -0.7)])  # head, pelvis (part-id order)
    assert np.allclose(first[K_WIDE], [(-1.3, -1.0 + 0.4 * K_WIDE - 0.6), (0.3, -1.0 + 0.4 * K_WIDE + 0.6)])
    assert wr.largest_spread(first) == pytest.approx((1.0, K_WIDE)) and wr.parts_spread(first[0]) == pytest.approx(0.5)
    assert tel.all_xz("car")[749] == [(1.0, 2.0 + 1.5 * 749)]
    with pytest.raises(wr.RingError, match="no part of nobody"):
        tel.centre("nobody", 0)


def test_a_missing_or_repeated_telemetry_row_is_an_error_naming_the_part_and_frame(tmp_path):
    write_evidence(tmp_path / "a", drop=("humanoid", "head", 3))
    tel = wr.Telemetry(tmp_path / "a" / "telemetry" / "actors.csv", ["humanoid"])
    tel.centre("humanoid", 2)
    with pytest.raises(wr.RingError, match=r"humanoid/head has no row at t = 0\.16 s \(capture index 3\)"):
        tel.centre("humanoid", 3)
    write_evidence(tmp_path / "b", duplicate=("car", "body", 2))
    tel = wr.Telemetry(tmp_path / "b" / "telemetry" / "actors.csv", ["car"])
    with pytest.raises(wr.RingError, match="two rows"):
        tel.centre("car", 2)
    # beyond the rows there is none either (k = 750 is not a capture time of the file)
    with pytest.raises(wr.RingError, match="no row"):
        tel.centre("car", 750)
    # the radius reads every frame: the first missing row is named
    with pytest.raises(wr.RingError, match=r"humanoid/head has no row at t = 0\.16 s \(capture index 3\)"):
        wr.Telemetry(tmp_path / "a" / "telemetry" / "actors.csv", ["humanoid"]).all_xz("humanoid")
    write_evidence(tmp_path / "c", drop=("humanoid", "pelvis", 749))
    tel = wr.Telemetry(tmp_path / "c" / "telemetry" / "actors.csv", ["humanoid"])
    with pytest.raises(wr.RingError, match=r"humanoid/pelvis has no row at t = 30\.00 s \(capture index 749\)"):
        tel.all_xz("humanoid")  # the last capture time is needed too
    write_evidence(tmp_path / "d", duplicate=("humanoid", "head", 400))
    with pytest.raises(wr.RingError, match=r"two rows at t = 16\.04 s \(capture index 400\)"):
        wr.Telemetry(tmp_path / "d" / "telemetry" / "actors.csv", ["humanoid"]).all_xz("humanoid")
    with pytest.raises(wr.RingError):
        wr.Telemetry(tmp_path / "missing.csv", ["car"])


# --- the deliverable ----------------------------------------------------------------------------------------
def ringed(world, run_id="fake-run", **evidence):
    entry = world.add(run_id, **evidence)
    out = world.video / "out" / run_id
    marks = wr.ring_run(entry, world.deliver / run_id, out)
    return entry, out, marks


def centre_px(k):
    cam = camera()
    out = {}
    for name, parts in (("humanoid", humanoid_parts(k)), ("car", car_parts(k))):
        xs = list(parts.values())
        c = tuple(sum(p[i] for p in xs) / len(xs) for i in range(3))
        out[name] = cam.project(c)
    return out


def test_the_ringed_deliverable(world):
    entry, out, marks = ringed(world)
    src = world.deliver / "fake-run"
    assert sorted(read_tree(out)) == sorted(read_tree(src))  # the same files, no more
    assert (out / "follow_tstar.png").read_bytes() == (src / "follow_tstar.png").read_bytes()
    assert (out / "replay_check.json").read_bytes() == (src / "replay_check.json").read_bytes()
    frames = json.loads((out / "frames.json").read_text(encoding="utf-8"))
    old = json.loads((src / "frames.json").read_text(encoding="utf-8"))
    assert frames["screen_marks"] == marks
    assert {k: v for k, v in frames.items() if k not in ("screen_marks", "files")} == {k: v for k, v in old.items() if k != "files"}
    for new_file, old_file in zip(frames["files"], old["files"], strict=True):
        assert {k: v for k, v in new_file.items() if k != "sha256"} == {k: v for k, v in old_file.items() if k != "sha256"}
        assert new_file["sha256"] == hashlib.sha256((out / new_file["path"]).read_bytes()).hexdigest()  # the delivered file's
        assert (new_file["sha256"] == old_file["sha256"]) == (new_file["path"] == "follow_tstar.png")  # only C unchanged
    assert not SEALED_WORDS.search((out / "frames.json").read_text(encoding="utf-8"))

    # screen_marks: the rule, the colours and widths, the actors in body-id order with R, r, the frames in file order
    assert {k: marks[k] for k in marks if k not in ("actors", "frames")} == {
        "rule": "wp10-rings/v2", "addendum_sha256": wr.ADDENDUM_SHA256, "addendum_6a_sha256": wr.ADDENDUM_6A_SHA256,
        "color": [255, 255, 255], "outline": [0, 0, 0], "line_px": 3, "outline_px": 1, "ground_y": 0,
        "f_px": pytest.approx(F),
    }  # fmt: skip
    assert wr.ADDENDUM_SHA256.startswith("d4f474a3") and len(wr.ADDENDUM_SHA256) == 64  # addendum 6
    assert wr.ADDENDUM_6A_SHA256.startswith("fec66124") and len(wr.ADDENDUM_6A_SHA256) == 64  # addendum 6a
    assert marks["addendum_sha256"] != marks["addendum_6a_sha256"]
    scale = F / 10
    car, human = marks["actors"]
    assert car == {
        "body_id": "car", "R_m": 0.3, "R_source": "collider_size_m", "R_frame_k": None, "r_m": pytest.approx(0.7), "r_px": 17,
    }  # fmt: skip
    assert car["r_px"] == max(14, round(0.7 * scale))
    assert human["body_id"] == "humanoid" and human["R_source"] == "telemetry"
    assert human["R_frame_k"] == K_WIDE  # the frame of the largest spread, not one of the pictures' (k = 0 would give 0.65)
    assert human["R_m"] == pytest.approx(1.15) and human["r_m"] == pytest.approx(1.55)
    assert human["r_px"] == round(1.55 * scale) == 38
    assert set(human) == {"body_id", "R_m", "R_source", "R_frame_k", "r_m", "r_px"}
    ringed_files = ["top_first.png", "top_tstar.png", *(f"clip/frame_{i:04d}.png" for i in range(len(KS_CLIP)))]
    assert [f["file"] for f in marks["frames"]] == ringed_files  # C is not in it
    assert [f["k"] for f in marks["frames"]] == [K_FIRST, K_TSTAR, *KS_CLIP]
    assert [f["t"] for f in marks["frames"]] == [float(capture_time(k)) for k in (K_FIRST, K_TSTAR, *KS_CLIP)]
    for frame in marks["frames"]:
        assert [m["body_id"] for m in frame["marks"]] == ["car", "humanoid"]
        expected = centre_px(frame["k"])
        for m in frame["marks"]:
            assert m["center_px"] == pytest.approx(expected[m["body_id"]])  # every mark keeps its centre
            assert set(m) in ({"body_id", "center_px"}, {"body_id", "center_px", "off_frame"})
            assert m.get("off_frame", True) is True  # off_frame is only ever true, and only present when true


def test_the_radius_reads_all_750_frames_and_a_frame_outside_the_pictures_decides(world):
    entry, out, marks = ringed(world)
    human = next(a for a in marks["actors"] if a["body_id"] == "humanoid")
    assert K_WIDE not in [f["k"] for f in marks["frames"]]  # no picture is of that frame
    assert human["R_frame_k"] == K_WIDE and human["R_m"] == pytest.approx(1.0 + 0.15)
    # the same ring is drawn in every picture (once per run per actor), and only with that radius
    for frame in marks["frames"]:
        m = next(m for m in frame["marks"] if m["body_id"] == "humanoid")
        before = wr.read_png(world.deliver / "fake-run" / frame["file"])
        after = wr.read_png(out / frame["file"])
        expected = before.copy()
        car = next(m for m in frame["marks"] if m["body_id"] == "car")
        if not car.get("off_frame"):  # body-id order: the car's ring first, then the humanoid's on top
            wr.draw_ring(expected, *car["center_px"], next(a for a in marks["actors"] if a["body_id"] == "car")["r_px"])
        wr.draw_ring(expected, *m["center_px"], human["r_px"])
        assert (after == expected).all(), frame["file"]
    # a collider-sized actor needs no more rows than the pictures': the car's frame 300 is not in the file
    world2 = world.tmp / "w2"
    write_evidence(world2 / "ev", drop=("car", "body", 300))
    entry2 = write_deliverable(world2 / "deliver" / "r2", "r2", world2 / "ev")
    assert wr.ring_run(entry2, world2 / "deliver" / "r2", world.video / "out2")["actors"][0]["R_frame_k"] is None


def test_the_old_k0_rule_is_not_what_the_ring_uses(world):
    entry, out, marks = ringed(world)
    tel = wr.Telemetry(Path(entry["evidence_dir"]) / wr.ACTORS_CSV, ["humanoid"])
    by_k = tel.all_xz("humanoid")
    old = wr.ring_radius(wr.Actor("humanoid", None), {0: by_k[0]}, F / 10)
    human = next(a for a in marks["actors"] if a["body_id"] == "humanoid")
    assert old.R_m == pytest.approx(0.65) and old.r_px == 26  # what addendum 6 gave
    assert human["R_m"] > old.R_m and human["r_px"] > old.r_px  # addendum 6a: the larger ring
    assert human["R_m"] == pytest.approx(wr.largest_spread(by_k)[0] + 0.15)


def test_only_ring_pixels_change_and_they_are_the_rule_s(world):
    entry, out, marks = ringed(world)
    src = world.deliver / "fake-run"
    for frame in marks["frames"]:
        before = wr.read_png(src / frame["file"])
        after = wr.read_png(out / frame["file"])
        expected = before.copy()
        for m, ring in zip(frame["marks"], marks["actors"], strict=True):  # body-id order
            assert m["body_id"] == ring["body_id"]
            if not m.get("off_frame"):  # an off_frame ring is not drawn
                u, v = m["center_px"]
                ref = reference(H, W, u, v, ring["r_px"])
                painted = (ref != 50).any(axis=2)
                expected[..., :3][painted] = ref[painted]
        assert (after == expected).all(), frame["file"]
        assert (after[..., 3] == 255).all()
        changed = (after != before).any(axis=2)
        assert {tuple(p) for p in after[changed][:, :3]} <= {(255, 255, 255), (0, 0, 0)}
    first = marks["frames"][0]
    assert not any("off_frame" in m for m in first["marks"])
    assert (wr.read_png(out / "top_first.png") != wr.read_png(src / "top_first.png")).any()


def test_an_actor_leaving_the_image_is_recorded_off_frame_and_not_drawn(world):
    entry, out, marks = ringed(world)
    src = world.deliver / "fake-run"
    car = {f["k"]: next(m for m in f["marks"] if m["body_id"] == "car") for f in marks["frames"]}
    humanoid = [next(m for m in f["marks"] if m["body_id"] == "humanoid") for f in marks["frames"]]
    assert not any("off_frame" in m for m in humanoid)  # the humanoid stays on the image
    assert car[0]["center_px"][0] == pytest.approx(160 + F * 2 / 9.5)
    assert car[3]["center_px"][0] == pytest.approx(160 + F * 6.5 / 9.5) and car[3]["center_px"][0] > W  # the centre is
    assert "off_frame" not in car[3]  # outside the image, but the ring (r = 17 px) still reaches it: drawn, clipped
    for k in (4, 5):  # off the image: no ring, but the centre is still recorded
        assert set(car[k]) == {"body_id", "center_px", "off_frame"} and car[k]["off_frame"] is True
        assert car[k]["center_px"] == pytest.approx(centre_px(k)["car"]) and car[k]["center_px"][0] > W + 17
    # the files agree: in the k = 4 and k = 5 clip frames only the humanoid's ring is on the picture
    for name, k in (("clip/frame_0003.png", 4), ("clip/frame_0004.png", 5)):
        before, after = wr.read_png(src / name), wr.read_png(out / name)
        only_humanoid = before.copy()
        u, v = next(m for f in marks["frames"] if f["file"] == name for m in f["marks"] if m["body_id"] == "humanoid")["center_px"]
        wr.draw_ring(only_humanoid, u, v, next(a for a in marks["actors"] if a["body_id"] == "humanoid")["r_px"])
        assert (after == only_humanoid).all(), name
    # k = 3: the car's ring is clipped by the right edge but drawn
    name = "clip/frame_0002.png"
    before, after = wr.read_png(src / name), wr.read_png(out / name)
    assert (after[:, 295:] != before[:, 295:]).any()  # the left side of the car's ring, u - r = 312 .. (the humanoid is far left)


def test_same_input_same_bytes(world):
    entry = world.add("fake-run")
    src = world.deliver / "fake-run"
    wr.ring_run(entry, src, world.video / "one")
    wr.ring_run(entry, src, world.video / "two")
    assert read_tree(world.video / "one") == read_tree(world.video / "two")


def test_rgb_deliverables_stay_rgb(tmp_path, monkeypatch):
    world = World(tmp_path, monkeypatch)
    ev = tmp_path / "ev"
    write_evidence(ev)
    entry = write_deliverable(world.deliver / "rgb-run", "rgb-run", ev, mode="RGB")
    wr.ring_run(entry, world.deliver / "rgb-run", world.video / "out")
    assert Image.open(world.video / "out" / "top_tstar.png").mode == "RGB"


def test_a_run_without_actors_gets_empty_marks(tmp_path, monkeypatch):
    world = World(tmp_path, monkeypatch)
    ev = tmp_path / "ev"
    write_evidence(ev, actors=())
    entry = write_deliverable(world.deliver / "none", "none", ev)
    marks = wr.ring_run(entry, world.deliver / "none", world.video / "out")
    assert marks["actors"] == [] and all(f["marks"] == [] for f in marks["frames"])
    assert np.array_equal(wr.read_png(world.video / "out" / "top_tstar.png"), wr.read_png(world.deliver / "none" / "top_tstar.png"))


def test_200_clip_frames(tmp_path, monkeypatch):
    world = World(tmp_path, monkeypatch)
    ev = tmp_path / "ev"
    write_evidence(ev)
    ks = [i % 12 for i in range(200)]
    entry = write_deliverable(world.deliver / "r200", "r200", ev, clip=ks)
    marks = wr.ring_run(entry, world.deliver / "r200", world.video / "out")
    assert len(marks["frames"]) == 202
    assert len([p for p in (world.video / "out" / "clip").iterdir()]) == 200


# --- refusals -------------------------------------------------------------------------------------------------
def test_a_missing_telemetry_row_gives_no_deliverable(world):
    entry = world.add("fake-run", drop=("humanoid", "pelvis", 4))
    out = world.video / "out"
    with pytest.raises(wr.RingError, match=r"humanoid/pelvis has no row at t = 0\.20 s \(capture index 4\)"):
        wr.ring_run(entry, world.deliver / "fake-run", out)
    assert not out.exists() and not (world.video / "out.partial").exists()


def test_a_missing_row_at_a_frame_no_picture_shows_refuses_a_telemetry_sized_actor(world):
    entry = world.add("fake-run", drop=("humanoid", "head", 300))  # capture index 300 is not in any picture
    out = world.video / "out"
    with pytest.raises(wr.RingError, match=r"humanoid/head has no row at t = 12\.04 s \(capture index 300\)"):
        wr.ring_run(entry, world.deliver / "fake-run", out)
    assert not out.exists() and not (world.video / "out.partial").exists()
    entry = world.add("last", drop=("humanoid", "pelvis", 749))  # the last capture time is needed too
    with pytest.raises(wr.RingError, match=r"capture index 749"):
        wr.ring_run(entry, world.deliver / "last", world.video / "out-last")
    assert not (world.video / "out-last").exists()


def test_a_sealed_word_in_the_new_frames_json_refuses_the_delivery(world):
    entry = world.add("fake-run", ids={"car": "bypass_car"})  # "pass" is a sealed word
    out = world.video / "out"
    with pytest.raises(wr.RingError, match="sealed word 'pass'"):
        wr.ring_run(entry, world.deliver / "fake-run", out)
    assert not out.exists() and not (world.video / "out.partial").exists()


def test_the_unringed_deliverable_is_checked(world):
    entry = world.add("fake-run")
    src = world.deliver / "fake-run"
    out = world.video / "out"
    wr.ring_run(entry, src, out)
    with pytest.raises(wr.RingError, match="already has screen_marks"):  # a ringed one is not ringed again
        wr.ring_run(entry, out, world.video / "again")
    (src / "extra.txt").write_text("x", encoding="utf-8")
    with pytest.raises(wr.RingError, match="exactly the deliverable's files"):
        wr.ring_run(entry, src, world.video / "x1")
    (src / "extra.txt").unlink()
    data = (src / "top_tstar.png").read_bytes()
    (src / "top_tstar.png").write_bytes(wr.png_bytes(base_image(77)))  # not the file frames.json lists
    with pytest.raises(wr.RingError, match="sha256"):
        wr.ring_run(entry, src, world.video / "x2")
    (src / "top_tstar.png").write_bytes(data)
    frames = json.loads((src / "frames.json").read_text(encoding="utf-8"))
    frames["top_camera"]["image_up_axis"] = "+x"
    (src / "frames.json").write_text(json.dumps(frames), encoding="utf-8")
    with pytest.raises(wr.RingError, match="image right"):
        wr.ring_run(entry, src, world.video / "x3")
    assert not any((world.video / n).exists() for n in ("x1", "x2", "x3", "x1.partial", "x2.partial", "x3.partial"))


def test_an_existing_out_is_never_overwritten_and_out_is_below_video_root(world, tmp_path):
    entry = world.add("fake-run")
    src = world.deliver / "fake-run"
    (world.video / "out").mkdir()
    with pytest.raises(wr.Refused, match="never overwritten"):
        wr.ring_run(entry, src, world.video / "out")
    with pytest.raises(wr.Refused, match="outside"):
        wr.ring_run(entry, src, tmp_path / "elsewhere")


def test_nothing_sealed_is_opened(world, opened):
    entry = world.add("fake-run")
    wr.ring_run(entry, world.deliver / "fake-run", world.video / "out")
    names = [Path(n).name for n in opened]
    for sealed in SEALED_EVIDENCE_FILES:
        assert sealed not in names, sealed
    evidence_opened = sorted({Path(n).name for n in opened if "/archive/" in n})
    assert evidence_opened == ["actors.csv", "build_manifest.json"]


# --- the command line ---------------------------------------------------------------------------------------
def test_cli_ring(world, capsys):
    world.add("fake-run")
    out = world.video / "cli-out"
    argv = ["ring", "--run-id", "fake-run", "--unringed", str(world.deliver / "fake-run"), "--out", str(out), "--plan", str(world.plan)]
    assert wr.main(argv) == 0
    assert f"fake-run: ringed, 2 actors, 7 frames, 2 off_frame: {out}" in capsys.readouterr().out
    frames = json.loads((out / "frames.json").read_text(encoding="utf-8"))
    assert frames["screen_marks"]["rule"] == "wp10-rings/v2"
    assert wr.main(argv) == 2  # out exists: never overwritten
    assert "refused" in capsys.readouterr().err
    assert wr.main([*argv[:-1], str(world.video / "no-such-plan.json")]) == 2
    nope = ["ring", "--run-id", "nope", "--unringed", str(world.deliver), "--out", str(world.video / "o2"), "--plan", str(world.plan)]
    assert wr.main(nope) == 2  # not in the plan
    outside = ["ring", "--run-id", "fake-run", "--unringed", str(world.deliver / "fake-run"), "--out", str(world.tmp / "outside"), "--plan", str(world.plan)]
    assert wr.main(outside) == 2  # not below VIDEO_ROOT
    assert not (world.tmp / "outside").exists()


def test_cli_ring_error_is_exit_4_and_the_line_has_no_sealed_word(world, capsys):
    world.add("fake-run", drop=("car", "body", 2))
    argv = ["ring", "--run-id", "fake-run", "--unringed", str(world.deliver / "fake-run"), "--out", str(world.video / "o"), "--plan", str(world.plan)]
    assert wr.main(argv) == 4
    out = capsys.readouterr().out
    assert "not ringed" in out and "car/body has no row" in out and not SEALED_WORDS.search(out)
    assert not (world.video / "o").exists()


# --- batch ----------------------------------------------------------------------------------------------------
def batch_argv(world, *words):
    return ["batch", *words, "--plan", str(world.plan), "--deliver-root", str(world.deliver)]


def test_batch_moves_the_unringed_aside_and_rings_in_place(world, capsys):
    world.add("run-a")
    world.add("run-b", actors=("humanoid",))
    before = {r: read_tree(world.deliver / r) for r in ("run-a", "run-b")}
    assert wr.main(batch_argv(world, "--only", "run-a", "run-b")) == 0
    for run in ("run-a", "run-b"):
        assert read_tree(world.unringed / run) == before[run]  # the unringed copy, byte for byte
        now = read_tree(world.deliver / run)
        assert sorted(now) == sorted(before[run])
        assert wr.has_screen_marks(world.deliver / run) and not wr.has_screen_marks(world.unringed / run)
        assert now["follow_tstar.png"] == before[run]["follow_tstar.png"] and now["top_tstar.png"] != before[run]["top_tstar.png"]
    assert sorted(p.name for p in world.deliver.iterdir()) == ["run-a", "run-b"]  # no stray file in renders-raw
    assert sorted(p.name for p in world.unringed.iterdir()) == ["run-a", "run-b"]
    assert list(world.staging.iterdir()) == []  # the staging is gone
    out = capsys.readouterr().out
    assert "run-a: ringed" in out and "run-b: ringed" in out and "2 runs, 0 not ringed" in out

    # idempotent: a second batch skips both and changes nothing
    snapshot = {r: read_tree(world.deliver / r) for r in ("run-a", "run-b")}
    unringed_snapshot = {r: read_tree(world.unringed / r) for r in ("run-a", "run-b")}
    assert wr.main(batch_argv(world, "--only", "run-a", "run-b")) == 0
    assert "run-a: skipped (already ringed)" in capsys.readouterr().out
    assert {r: read_tree(world.deliver / r) for r in ("run-a", "run-b")} == snapshot
    assert {r: read_tree(world.unringed / r) for r in ("run-a", "run-b")} == unringed_snapshot
    assert wr.main(batch_argv(world, "--all")) == 0
    assert {r: read_tree(world.deliver / r) for r in ("run-a", "run-b")} == snapshot


OTHER_RULES = {  # what a deliverable that is not ringed under this rule can carry: the marks it has, and the rule they name
    "v1": (lambda marks: {**marks, "rule": "wp10-rings/v1"}, "wp10-rings/v1"),
    "null-rule": (lambda marks: {**marks, "rule": None}, None),
    "no-rule": (lambda marks: {k: v for k, v in marks.items() if k != "rule"}, None),
    "not-an-object": (lambda marks: "ringed", None),
}


@pytest.mark.parametrize("case", sorted(OTHER_RULES))
def test_batch_skips_only_a_deliverable_ringed_under_this_rule(world, capsys, case):
    """Final review 3, m4: idempotence is by rule, not by the key. A deliverable with ``screen_marks`` of another rule (Task 16's
    v1, k = 0 radius) is a RingError, left as it was (the batch goes on), not 'skipped (already ringed)'."""
    mutate, rule = OTHER_RULES[case]
    world.add("run-a")
    world.add("run-b")
    assert wr.main(batch_argv(world, "--only", "run-a")) == 0  # run-a is ringed under this rule: skipped by a second batch
    path = world.deliver / "run-a" / "frames.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["screen_marks"]["rule"] == wr.RULE == wr.ringed_rule(world.deliver / "run-a")
    assert wr.main(batch_argv(world, "--only", "run-a")) == 0 and "run-a: skipped (already ringed)" in capsys.readouterr().out
    path.write_text(json.dumps({**doc, "screen_marks": mutate(doc["screen_marks"])}), encoding="utf-8")
    before, unringed = read_tree(world.deliver / "run-a"), read_tree(world.unringed / "run-a")
    assert wr.has_screen_marks(world.deliver / "run-a") and wr.ringed_rule(world.deliver / "run-a") == rule
    assert wr.main(batch_argv(world, "--only", "run-a", "run-b")) == 4
    out = capsys.readouterr().out
    assert f"run-a: not ringed, left as it was: {world.deliver / 'run-a'} is ringed under rule {rule!r}, not 'wp10-rings/v2'; re-ring" in out
    assert "from the unringed copy" in out and "run-a: skipped" not in out and "run-b: ringed" in out
    assert "2 runs, 1 not ringed" in out and not SEALED_WORDS.search(out.replace(str(world.tmp), ""))
    assert read_tree(world.deliver / "run-a") == before and read_tree(world.unringed / "run-a") == unringed  # nothing touched
    assert list(world.staging.iterdir()) == [] and wr.has_screen_marks(world.deliver / "run-b")  # the next run was done


def test_batch_ringed_deliverable_equals_the_ring_command_s(world):
    entry = world.add("run-a")
    wr.ring_run(entry, world.deliver / "run-a", world.video / "direct")
    assert wr.main(batch_argv(world, "--only", "run-a")) == 0
    assert read_tree(world.deliver / "run-a") == read_tree(world.video / "direct")


def test_batch_all_skips_runs_without_a_deliverable(world, capsys):
    world.add("run-a")
    failed = world.add("run-failed")
    import shutil

    shutil.rmtree(world.deliver / "run-failed")
    (world.deliver / "run-failed").mkdir()
    (world.deliver / "run-failed" / "FAILED.txt").write_text("not produced\n", encoding="utf-8")
    world.entries.append({**failed, "run_id": "run-absent"})
    world.plan.write_text(json.dumps({"entries": world.entries}), encoding="utf-8")
    assert wr.main(batch_argv(world, "--all")) == 0
    out = capsys.readouterr().out
    assert "run-failed: no delivered frames, skipped" in out and "run-absent: no delivered frames, skipped" in out
    assert wr.has_screen_marks(world.deliver / "run-a")
    assert read_tree(world.deliver / "run-failed") == {"FAILED.txt": b"not produced\n"}
    assert not (world.unringed / "run-failed").exists() and not (world.unringed / "run-absent").exists()
    assert wr.main(batch_argv(world, "--only", "nope")) == 2  # not in the plan: refused before anything is touched


def test_batch_failure_leaves_the_deliverable_as_it_was_and_goes_on(world, capsys):
    world.add("run-a", drop=("humanoid", "pelvis", 4))
    world.add("run-b")
    before = read_tree(world.deliver / "run-a")
    assert wr.main(batch_argv(world, "--only", "run-a", "run-b")) == 4
    assert read_tree(world.deliver / "run-a") == before and not (world.unringed / "run-a").exists()
    assert wr.has_screen_marks(world.deliver / "run-b")  # the batch went on
    assert list(world.staging.iterdir()) == []
    out = capsys.readouterr().out
    assert "run-a: not ringed, left as it was" in out and "2 runs, 1 not ringed" in out


def test_batch_never_overwrites_an_existing_unringed_copy(world):
    world.add("run-a")
    before = read_tree(world.deliver / "run-a")
    (world.unringed / "run-a").mkdir(parents=True)
    (world.unringed / "run-a" / "keep.txt").write_text("someone else's", encoding="utf-8")
    assert wr.main(batch_argv(world, "--only", "run-a")) == 4  # not a deliverable: refused
    assert read_tree(world.unringed / "run-a") == {"keep.txt": b"someone else's"}
    assert read_tree(world.deliver / "run-a") == before

    # a complete unringed copy that differs from the deliverable being replaced: nothing is replaced
    import shutil

    shutil.rmtree(world.unringed / "run-a")
    shutil.copytree(world.deliver / "run-a", world.unringed / "run-a")
    other = world.unringed / "run-a" / "replay_check.json"
    other.write_text('{"schema_version": "video-wp10-replay-check/v2", "other": 1}\n', encoding="utf-8")
    unringed_before = read_tree(world.unringed / "run-a")
    assert wr.main(batch_argv(world, "--only", "run-a")) == 4
    assert read_tree(world.unringed / "run-a") == unringed_before and read_tree(world.deliver / "run-a") == before
    assert list(world.staging.iterdir()) == []


def test_batch_resumes_after_an_interruption(world):
    entry = world.add("run-a")
    before = read_tree(world.deliver / "run-a")
    # interrupted after the unringed copy was made: it equals the deliverable, the batch goes on from it
    import shutil

    shutil.copytree(world.deliver / "run-a", world.unringed / "run-a")
    assert wr.main(batch_argv(world, "--only", "run-a")) == 0
    assert wr.has_screen_marks(world.deliver / "run-a") and read_tree(world.unringed / "run-a") == before
    # interrupted after the deliverable was set aside and before the ringed one was put in: it is rebuilt from the copy
    done = read_tree(world.deliver / "run-a")
    shutil.rmtree(world.deliver / "run-a")
    assert wr.main(batch_argv(world, "--only", "run-a")) == 0
    assert read_tree(world.deliver / "run-a") == done and read_tree(world.unringed / "run-a") == before
    assert entry["run_id"] == "run-a"


def test_batch_oserror_in_the_unringed_copy_is_that_run_s_failure_and_the_state_stays_consistent(world, monkeypatch, capsys):
    world.add("run-a")
    world.add("run-b")
    before = read_tree(world.deliver / "run-a")
    real_copy = wr.copy_verified

    def flaky(src, dst):
        if "run-a" in Path(dst).parts and "unringed" in Path(dst).parts:  # the copy into the staging's unringed dir
            raise OSError("sha256 differs after the copy")
        return real_copy(src, dst)

    monkeypatch.setattr(wr, "copy_verified", flaky)
    assert wr.main(batch_argv(world, "--only", "run-a", "run-b")) == 4  # not a traceback: exit 4 and the batch goes on
    out = capsys.readouterr().out
    assert "run-a: not ringed, left as it was: OSError: sha256 differs after the copy" in out and "2 runs, 1 not ringed" in out
    assert read_tree(world.deliver / "run-a") == before and not (world.unringed / "run-a").exists()
    assert wr.has_screen_marks(world.deliver / "run-b")  # the next run was done
    assert list(world.staging.iterdir()) == []
    monkeypatch.setattr(wr, "copy_verified", real_copy)  # the cause is gone: the next batch rings it
    assert wr.main(batch_argv(world, "--only", "run-a", "run-b")) == 0
    assert wr.has_screen_marks(world.deliver / "run-a") and read_tree(world.unringed / "run-a") == before


def test_batch_oserror_in_the_swap_puts_the_deliverable_back(world, monkeypatch, capsys):
    world.add("run-a")
    before = read_tree(world.deliver / "run-a")
    real_rename = os.rename

    def flaky(src, dst, *args, **kwargs):
        if Path(src).name == "ringed" and Path(dst).name == "run-a":  # the last step: the ringed directory in
            raise OSError(28, "No space left on device")
        return real_rename(src, dst, *args, **kwargs)

    monkeypatch.setattr(wr.os, "rename", flaky)
    assert wr.main(batch_argv(world, "--only", "run-a")) == 4
    assert "run-a: not ringed, left as it was: OSError" in capsys.readouterr().out
    assert read_tree(world.deliver / "run-a") == before  # set aside and put back
    assert read_tree(world.unringed / "run-a") == before  # the verified unringed copy stays, it is not in the way
    assert list(world.staging.iterdir()) == [] and not wr.has_screen_marks(world.deliver / "run-a")
    monkeypatch.setattr(wr.os, "rename", real_rename)
    assert wr.main(batch_argv(world, "--only", "run-a")) == 0  # the next batch goes on from the unringed copy
    assert wr.has_screen_marks(world.deliver / "run-a") and read_tree(world.unringed / "run-a") == before


def test_batch_a_corrupt_png_is_that_run_s_failure(world, capsys):
    world.add("run-a")
    world.add("run-b")
    src = world.deliver / "run-a"
    (src / "top_tstar.png").write_bytes(b"this is not a png, though it is long enough to be read as a header")
    frames = json.loads((src / "frames.json").read_text(encoding="utf-8"))
    for f in frames["files"]:  # frames.json lists the corrupt file's own sha256, so only png_size can notice
        if f["path"] == "top_tstar.png":
            f["sha256"] = hashlib.sha256((src / "top_tstar.png").read_bytes()).hexdigest()
    (src / "frames.json").write_text(json.dumps(frames, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    before = read_tree(src)
    assert wr.main(batch_argv(world, "--only", "run-a", "run-b")) == 4
    assert "run-a: not ringed, left as it was: ValueError" in capsys.readouterr().out
    assert read_tree(src) == before and not (world.unringed / "run-a").exists()
    assert wr.has_screen_marks(world.deliver / "run-b") and list(world.staging.iterdir()) == []


def test_cli_ring_oserror_is_exit_4_and_leaves_no_output(world, monkeypatch, capsys):
    world.add("fake-run")

    def broken(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(wr, "copy_verified", broken)
    out = world.video / "o"
    argv = ["ring", "--run-id", "fake-run", "--unringed", str(world.deliver / "fake-run"), "--out", str(out), "--plan", str(world.plan)]
    assert wr.main(argv) == 4
    assert "not ringed: OSError: disk full" in capsys.readouterr().out
    assert not out.exists() and not (world.video / "o.partial").exists()


# --- the real delivered run (READ only) ---------------------------------------------------------------------
real = pytest.mark.skipif(
    REAL_SOURCE is None or not REAL_PLAN.is_file(), reason="the unringed delivered run is not here"
)


def test_the_real_source_is_the_unringed_copy_wherever_batch_left_it(tmp_path, monkeypatch):
    """I1: the real tests must not turn red once ``batch`` has ringed the live run: they read the aside copy then."""
    live, aside = tmp_path / "renders-raw" / "r", tmp_path / "renders-raw-unringed" / "r"
    monkeypatch.setattr(sys.modules[__name__], "REAL_LIVE", live)
    monkeypatch.setattr(sys.modules[__name__], "REAL_ASIDE", aside)

    def put(path, ringed):
        path.mkdir(parents=True)
        (path / "frames.json").write_text(json.dumps({"screen_marks": {}} if ringed else {}), encoding="utf-8")

    assert real_unringed() is None  # nothing here: skip
    put(live, ringed=False)
    assert real_unringed() == live  # before batch: the live deliverable
    (live / "frames.json").write_text(json.dumps({"screen_marks": {}}), encoding="utf-8")
    assert real_unringed() is None  # a ringed live run and no aside copy: skip, never fail
    put(aside, ringed=False)
    assert real_unringed() == aside  # after batch: the aside copy, whatever the live one is


@real
def test_real_run_the_humanoid_is_where_the_ring_says():
    entry = wr.plan_entry(wr.read_plan(REAL_PLAN), REAL_RUN)
    frames = json.loads((REAL_SOURCE / "frames.json").read_text(encoding="utf-8"))
    assert "screen_marks" not in frames  # the source is unringed (real_unringed), and it is only read
    cam = wr.camera_from_record(frames["top_camera"], frames["size"])  # also checks +z / -x
    assert (cam.right, cam.up) == (frames["top_camera"]["image_right_axis"], frames["top_camera"]["image_up_axis"])
    actors = wr.read_actors(Path(entry["evidence_dir"]))
    assert [a.body_id for a in actors] == ["humanoid"] and actors[0].collider_size_m is None
    tel = wr.Telemetry(Path(entry["evidence_dir"]) / wr.ACTORS_CSV, ["humanoid"])
    by_k = tel.all_xz("humanoid")
    ring = wr.ring_radius(actors[0], by_k, cam.ground_px_per_m)
    assert ring.R_source == "telemetry" and 0.3 <= ring.R_m < 2.0 and ring.r_px >= 14
    # addendum 6a: the largest spread of the 750 frames (k = 192 in this run), not the 0.2203 m of k = 0 (R 0.3703, 26 px)
    old = wr.ring_radius(actors[0], {0: by_k[0]}, cam.ground_px_per_m)
    assert (old.R_m, old.r_px) == (pytest.approx(0.37034665966973235), 26)
    assert ring.R_frame_k == 192 and ring.R_m == pytest.approx(0.5339920661563784) and ring.r_px == 32
    assert ring.r_m == pytest.approx(0.9339920661563784) and cam.ground_px_per_m == pytest.approx(34.0538, abs=1e-3)
    k = entry["tstar_index"]
    u, v = cam.project(tel.centre("humanoid", k))
    assert 0 <= u < 1280 and 0 <= v < 720
    pixels = wr.read_png(REAL_SOURCE / "top_tstar.png")[..., :3].astype(int)
    yy, xx = np.mgrid[0:720, 0:1280]

    def off_ground(u, v):
        """How far the pixels within ~0.4 m of (u, v) are from the colour of the ground around them (the median of
        an annulus clear of the ring's outline)."""
        d = np.hypot(xx + 0.5 - u, yy + 0.5 - v)
        ground = np.median(pixels[(d > ring.r_px + 6) & (d < ring.r_px + 40)], axis=0)
        return np.abs(pixels[d <= 0.35 * ring.r_px] - ground).max()

    assert off_ground(u, v) > 40  # the actor's own pixels are at the projected centre (measured: 82)
    for du, dv in ((60, 0), (-60, 0), (0, 60), (0, -60)):  # and bare ground 60 px away is not (measured: 6 .. 9)
        assert off_ground(u + du, v + dv) < 20


@real
def test_real_run_the_projection_puts_the_scene_where_the_picture_has_it():
    """The humanoid sits near the image centre, so it cannot tell a flipped axis. The ground of this scene does: the
    pad (x in -40..-13 at any z; x in -13..13 for z < 15) is grey concrete, everything else the brown terrain."""
    frames = json.loads((REAL_SOURCE / "frames.json").read_text(encoding="utf-8"))
    cam = wr.camera_from_record(frames["top_camera"], frames["size"])
    pixels = wr.read_png(REAL_SOURCE / "top_tstar.png")[..., :3].astype(int)

    def ground_colour(x, z):
        u, v = cam.project((x, 0.0, z))
        assert 5 <= u < 1275 and 5 <= v < 715, (x, z, u, v)
        patch = pixels[int(v) - 2 : int(v) + 3, int(u) - 2 : int(u) + 3].reshape(-1, 3).mean(axis=0)
        return "brown" if patch[0] - patch[2] > 15 else "grey" if abs(patch[0] - patch[2]) < 8 else "?"

    assert ground_colour(-13.3, 30.0) == "grey"  # -x is image up: v = 9, the pad x < -13
    assert ground_colour(-10.0, 30.0) == "brown"  # v = 121: no ground piece for z > 15
    assert ground_colour(0.0, 14.0) == "grey"  # +z is image right: u = 607, the pad up to z = 15
    assert ground_colour(0.0, 16.0) == "brown"  # u = 675


@real
def test_real_run_the_unringed_deliverable_has_the_planned_layout_and_frames_json_round_trips():
    entry = wr.plan_entry(wr.read_plan(REAL_PLAN), REAL_RUN)
    frames = json.loads((REAL_SOURCE / "frames.json").read_text(encoding="utf-8"))
    assert wr._listing(REAL_SOURCE) == deliverable_names(entry)
    assert [(f["path"], f["camera"], f["capture_index"]) for f in frames["files"]] == deliverable_images(entry)
    assert len(frames["files"]) == 203 and frames["size"] == [1280, 720] and frames["files"][0]["capture_index"] == 0
    text = (REAL_SOURCE / "frames.json").read_text(encoding="utf-8")
    assert json.dumps(frames, indent=2, sort_keys=True) + "\n" == text  # the rewritten frames.json keeps every byte


ADDENDA = Path("/mnt/cold/scenelab-isarc27/v4/wp10")


@pytest.mark.skipif(not (ADDENDA / "WP10-render-request-D-v1-addendum-6a.md").is_file(), reason="the addenda are not here")
def test_real_the_two_addendum_hashes_are_the_files_hashes():
    for name, constant in (("6", wr.ADDENDUM_SHA256), ("6a", wr.ADDENDUM_6A_SHA256)):
        data = (ADDENDA / f"WP10-render-request-D-v1-addendum-{name}.md").read_bytes()
        assert hashlib.sha256(data).hexdigest() == constant


@pytest.mark.skipif(not REAL_PLAN.is_file(), reason="the plan is not here")
def test_real_the_radii_of_the_102_runs_under_addendum_6a():
    """Read only: every run's build_manifest.json and telemetry/actors.csv (no other file of an evidence directory). The
    old radius (k = 0 alone) against the new one (all 750 frames): the humanoids all grow, the 9 whose parts left the old
    ring in the trial are among them, the one-part pedestrians and balls sit on the 0.3 m floor either way."""
    entries = wr.read_plan(REAL_PLAN)
    if not all((Path(e["evidence_dir"]) / wr.ACTORS_CSV).is_file() for e in entries):
        pytest.skip("not every evidence directory is here")
    assert len(entries) == 102
    humanoids, outside_old, other = [], 0, []
    for entry in entries:
        evidence = Path(entry["evidence_dir"])
        actors = [a for a in wr.read_actors(evidence) if a.collider_size_m is None]
        tel = wr.Telemetry(evidence / wr.ACTORS_CSV, [a.body_id for a in actors])
        for actor in actors:
            by_k = tel.all_xz(actor.body_id)
            assert sorted(by_k) == list(range(750))  # a row of every part at every capture time
            old = wr.ring_radius(actor, {0: by_k[0]}, 30.0)
            new = wr.ring_radius(actor, by_k, 30.0)
            spread, k = wr.largest_spread(by_k)
            assert new.R_frame_k == k and new.R_m == max(spread + 0.15, 0.3) and new.R_m >= old.R_m
            assert all(wr.parts_spread(parts) <= new.R_m - 0.15 + 1e-12 for parts in by_k.values())  # no part outside
            if actor.body_id == "humanoid":
                humanoids.append((old, new))
                outside_old += spread > old.r_m  # a part of some frame beyond the old ring
            else:
                other.append((actor.body_id, len(by_k[0]), old.R_m, new.R_m))
    assert len(humanoids) == 44 and outside_old == 9  # Video's measurement (addendum 6a, 2)
    assert all(new.R_m > old.R_m for old, new in humanoids) and max(new.R_m - old.R_m for old, new in humanoids) < 0.7
    assert sorted({name for name, *_ in other}) == ["pedestrian", "pvc_ball_v1"] and len(other) == 35
    assert all(parts == 1 and old == new == 0.3 for _, parts, old, new in other)


# --- --redress (Task 17 fix round 1, PM R304): the redress plan, deliver, unringed and staging roots ----------------
REDRESS_KEYS = {
    "redress_layers": {"kept": ["humanoid", "pedestrian", "gear_humanoid", "gear_pedestrian"], "deactivated_objects": 31,
                       "reenabled_renderers": 4, "humanoid_avatars": 1, "pedestrian_avatars": 0, "gear_humanoid": 2, "gear_pedestrian": 0},
    "redress_template": {"sha256": "a" * 64, "origin": "manifest", "base_sha256": "b" * 64},
}  # fmt: skip


class RedressRoots:
    """The roots of redress mode in a tmp world (the module constants moved there), with runs delivered below them."""

    def __init__(self, world, monkeypatch):
        self.world = world
        self.deliver = world.tmp / "v4" / "wp10" / "renders-redress"
        self.unringed = world.tmp / "v4" / "wp10" / "renders-redress-unringed"
        self.raw = world.video / "raw" / "wp10-redress"
        self.staging = world.video / "wp10" / "rings-staging-redress"
        self.plan = self.raw / "plan.json"
        self.entries = []
        self.deliver.mkdir(parents=True)
        self.raw.mkdir(parents=True)
        monkeypatch.setattr(wr, "REDRESS_DELIVER_ROOT", self.deliver)
        monkeypatch.setattr(wr, "REDRESS_RAW_ROOT", self.raw)

    def add(self, run_id, **evidence):
        ev = self.world.tmp / "archive-redress" / run_id / "evidence"
        write_evidence(ev, **evidence)
        entry = write_deliverable(self.deliver / run_id, run_id, ev)
        path = self.deliver / run_id / "frames.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **REDRESS_KEYS}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        self.entries.append(entry)
        self.plan.write_text(json.dumps({"entries": self.entries}), encoding="utf-8")
        return entry


def test_the_redress_roots_are_the_redress_renders_and_beside_the_delivered_ones():
    from video import wp10_render

    assert (wr.REDRESS_DELIVER_ROOT, wr.REDRESS_RAW_ROOT) == (wp10_render.REDRESS_DELIVER_ROOT, wp10_render.REDRESS_RAW_ROOT)
    assert wr.REDRESS_UNRINGED_NAME == "renders-redress-unringed" and wr.REDRESS_STAGING_SUBDIR == ("wp10", "rings-staging-redress")
    assert wr.REDRESS_DELIVER_ROOT.parent / wr.REDRESS_UNRINGED_NAME != wr.DELIVER_ROOT.parent / wr.UNRINGED_NAME
    assert wr.REDRESS_STAGING_SUBDIR != wr.STAGING_SUBDIR and wr.REDRESS_RAW_ROOT != wr.RAW_ROOT


def test_batch_redress_rings_below_the_redress_roots_and_keeps_what_the_driver_wrote(world, monkeypatch, capsys):
    roots = RedressRoots(world, monkeypatch)
    roots.add("run-a")
    roots.add("run-b", actors=("humanoid",))
    before = {r: read_tree(roots.deliver / r) for r in ("run-a", "run-b")}
    assert wr.main(["batch", "--only", "run-a", "run-b", "--redress"]) == 0  # no --plan, no --deliver-root
    for run in ("run-a", "run-b"):
        assert read_tree(roots.unringed / run) == before[run]  # the unringed copy, byte for byte, in the sibling root
        assert wr.has_screen_marks(roots.deliver / run) and not wr.has_screen_marks(roots.unringed / run)
        frames = json.loads((roots.deliver / run / "frames.json").read_text(encoding="utf-8"))
        assert frames["redress_layers"] == REDRESS_KEYS["redress_layers"] and frames["redress_template"] == REDRESS_KEYS["redress_template"]
        unringed = json.loads((roots.unringed / run / "frames.json").read_text(encoding="utf-8"))
        assert {k: v for k, v in frames.items() if k not in ("files", "screen_marks")} == {k: v for k, v in unringed.items() if k != "files"}
    assert sorted(p.name for p in roots.deliver.iterdir()) == ["run-a", "run-b"]
    assert sorted(p.name for p in roots.unringed.iterdir()) == ["run-a", "run-b"]
    assert roots.staging.is_dir() and list(roots.staging.iterdir()) == []
    assert not world.staging.exists() and not world.unringed.exists() and list(world.deliver.iterdir()) == []  # the delivered runs' roots
    out = capsys.readouterr().out
    assert "run-a: ringed" in out and "2 runs, 0 not ringed" in out and not SEALED_WORDS.search(out)
    # idempotent in the redress roots too
    snapshot = {r: read_tree(roots.deliver / r) for r in ("run-a", "run-b")}
    assert wr.main(["batch", "--all", "--redress"]) == 0
    assert "run-a: skipped (already ringed)" in capsys.readouterr().out
    assert {r: read_tree(roots.deliver / r) for r in ("run-a", "run-b")} == snapshot


def test_batch_without_redress_has_the_delivered_defaults(world, monkeypatch, capsys):
    raw, deliver = world.video / "raw" / "wp10", world.tmp / "v4" / "wp10" / "renders-raw"
    monkeypatch.setattr(wr, "RAW_ROOT", raw)
    monkeypatch.setattr(wr, "DELIVER_ROOT", deliver)
    world.add("run-a")
    raw.mkdir(parents=True)
    (raw / "plan.json").write_text(world.plan.read_text(encoding="utf-8"), encoding="utf-8")
    assert wr.main(["batch", "--only", "run-a"]) == 0  # the plan, the deliver root, the unringed root and the staging by default
    assert wr.has_screen_marks(world.deliver / "run-a") and (world.unringed / "run-a" / "frames.json").is_file()
    assert world.staging.is_dir() and not (world.video / "wp10" / "rings-staging-redress").exists()
    assert "run-a: ringed" in capsys.readouterr().out
    # the redress mode reads its own plan (which is not there) and not the delivered runs'
    RedressRoots(world, monkeypatch)
    assert wr.main(["batch", "--only", "run-a", "--redress"]) == 2 and "wp10-redress/plan.json" in capsys.readouterr().err


def test_ring_redress_reads_the_redress_plan(world, monkeypatch, capsys):
    roots = RedressRoots(world, monkeypatch)
    roots.add("run-a")
    out = world.video / "redress-out"
    argv = ["ring", "--run-id", "run-a", "--unringed", str(roots.deliver / "run-a"), "--out", str(out)]
    assert wr.main([*argv, "--redress"]) == 0
    frames = json.loads((out / "frames.json").read_text(encoding="utf-8"))
    assert frames["redress_layers"] == REDRESS_KEYS["redress_layers"] and "screen_marks" in frames
    assert "run-a: ringed" in capsys.readouterr().out
    # without --redress the plan is the delivered runs' (RAW_ROOT/plan.json), which has no such file here
    monkeypatch.setattr(wr, "RAW_ROOT", world.video / "raw" / "wp10")
    assert wr.main([*argv[:-1], str(world.video / "redress-out-2")]) == 2
    assert "refused" in capsys.readouterr().err


def test_explicit_paths_win_over_the_redress_defaults(world, monkeypatch):
    RedressRoots(world, monkeypatch).add("run-a")  # the redress roots are there, and not used
    world.add("run-a", actors=("humanoid",))
    other = world.tmp / "other"
    argv = ["batch", "--only", "run-a", "--redress", "--plan", str(world.plan), "--deliver-root", str(world.deliver),
            "--unringed-root", str(other / "u"), "--staging-root", str(world.video / "wp10" / "mine")]  # fmt: skip
    assert wr.main(argv) == 0
    assert wr.has_screen_marks(world.deliver / "run-a") and (other / "u" / "run-a" / "frames.json").is_file()
    assert (world.video / "wp10" / "mine").is_dir() and not (world.video / "wp10" / "rings-staging-redress").exists()


def test_the_ring_help_names_redress(capsys):
    for command in ("ring", "batch"):
        with pytest.raises(SystemExit):
            wr.main([command, "--help"])
        assert "--redress" in capsys.readouterr().out
