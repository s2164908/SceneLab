"""DM1a shadow presence and DM1b ghost shadows from the shadow probes (S3-B30; 05 §11.1).

The probes here are drawn in Python from the same footprint geometry the verifier uses, with camera matrices built
the way Unity builds them (a look-at camera whose view space looks down -z, an OpenGL perspective projection): the
tests check the bookkeeping (core footprints, removal of overlaps, abstention, the two verdicts), and the Unity
capture's own recall on D1, D2 and D16 is the S3-B33 validation's.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.goal import GoalSpec
from scenelab.contracts.v2.scene import SceneSpec
from scenelab.verify_v2.shadows import (
    Box,
    Obb,
    _to_pixels,
    evaluate_shadows,
    ghost_occluder,
    shadow_footprint,
    shrink,
)
from scenelab.verify_v2.traces import EpisodeTrace, NavSample, ObjectSample, TraceHeader

REPO = Path(__file__).resolve().parents[2]
SPEC = SceneSpec.model_validate_json(
    (REPO / "catalogue/apartment_v1/reference/scene.json").read_bytes()
)
GOAL = GoalSpec.model_validate_json(
    (REPO / "catalogue/apartment_v1/reference/goal.json").read_bytes()
)
CAT = Catalogue.model_validate_json((REPO / "catalogue/apartment_v1/catalogue.json").read_bytes())
W, H = 640, 360
SUN = (
    math.cos(math.radians(30)) * 0.0,
    -math.sin(math.radians(30)),
    math.cos(math.radians(30)),
)  # towards +z


def _look_at(eye: np.ndarray, target: np.ndarray) -> np.ndarray:
    f = (target - eye) / np.linalg.norm(target - eye)
    r = np.cross(np.array([0.0, 1.0, 0.0]), f)
    r /= np.linalg.norm(r)
    u = np.cross(f, r)
    view = np.eye(4)
    view[0, :3], view[1, :3], view[2, :3] = r, u, -f
    view[:3, 3] = [-r @ eye, -u @ eye, f @ eye]
    return view


def _perspective(
    vfov_deg: float, aspect: float, near: float = 0.05, far: float = 500.0
) -> np.ndarray:
    t = 1.0 / math.tan(math.radians(vfov_deg) / 2)
    p = np.zeros((4, 4))
    p[0, 0], p[1, 1] = t / aspect, t
    p[2, 2], p[2, 3] = (far + near) / (near - far), 2 * far * near / (near - far)
    p[3, 2] = -1.0
    return p


def _trace(x: float, z: float, *objects: Box) -> EpisodeTrace:
    nav = NavSample(
        t=0.0,
        robot_id="jackal_0",
        position={"x": x, "y": 0.06, "z": z},
        yaw_deg=0.0,
        speed_m_s=0.0,
        path_status="complete",
        corners=[],
    )
    rows = tuple(
        ObjectSample(
            t=0.0,
            id=b.id,
            center={"x": b.cx, "y": b.cy, "z": b.cz},
            half_extents={"x": b.hx, "y": b.hy, "z": b.hz},
            yaw_deg=b.yaw_deg,
        )
        for b in objects
    )
    return EpisodeTrace(
        header=TraceHeader(spec_sha256="0" * 64, episode_seed=0, simulated=True),
        nav=(nav,),
        objects=rows,
    )


def _capture(
    tmp: Path,
    eye: tuple[float, float, float],
    *,
    draw_shadow: bool = True,
    ghost: bool = False,
    robot=(1.0, 1.5),
    rendered: list[Obb] | None = None,
    logged: list[Obb] | None = None,
    others: tuple[Box, ...] = (),
) -> Path:
    """A probe of the robot's shadow: drawn from the catalogue box, or from ``rendered`` parts (what the robot really
    draws); ``logged`` parts go into frames.json as the capture's shadow proxy."""
    view = _look_at(np.array(eye), np.array([robot[0], 0.0, robot[1]]))
    proj = _perspective(60.0, W / H)
    box = Box("jackal_0", robot[0], 0.125, robot[1], 0.2078, 0.125, 0.22845, 0.0)
    image = Image.new("RGBA", (W, H), (255, 0, 0, 255))  # lit support everywhere
    draw = ImageDraw.Draw(image)
    if draw_shadow:
        for caster in rendered or [box]:
            poly = _to_pixels(shadow_footprint(caster, SUN), view, proj, W, H, 0.05)
            assert poly is not None
            draw.polygon([tuple(p) for p in poly], fill=(0, 0, 0, 255))
    for other in others:  # other bodies' shadows, as Unity renders them
        poly = _to_pixels(shadow_footprint(other, SUN), view, proj, W, H, 0.05)
        assert poly is not None
        draw.polygon([tuple(p) for p in poly], fill=(0, 0, 0, 255))
    if ghost:
        draw.rectangle([0, 0, W // 4, H // 4], fill=(0, 0, 0, 255))  # a shadow nothing casts
    capture = tmp / "capture"
    (capture / "probe_a").mkdir(parents=True)
    image.save(capture / "probe_a" / "0000.png")
    frames = {
        "samples": [
            {
                "kind": "probe_a",
                "camera": "chase",
                "step": 0,
                "t": 0.0,
                "file": "probe_a/0000.png",
                "width": W,
                "height": H,
                "position": list(eye),
                "world_to_camera": view.flatten().tolist(),
                "projection": proj.flatten().tolist(),
                "sun_forward": list(SUN),
                **(
                    {}
                    if logged is None
                    else {
                        "casters": {
                            "jackal_0": [
                                {
                                    "part": o.id,
                                    "center": list(o.center),
                                    "axes": [list(a) for a in o.axes],
                                }
                                for o in logged
                            ]
                        }
                    }
                ),
            }
        ],
        "walls": [],
        "problems": [],
    }
    (capture / "frames.json").write_text(json.dumps(frames))
    return capture


def test_a_box_shadow_runs_away_from_the_sun_by_its_height_over_the_elevations_tangent() -> None:
    box = Box("b", 0.0, 0.5, 0.0, 0.5, 0.5, 0.5, 0.0)
    poly = shadow_footprint(box, SUN)
    assert poly[:, 0].min() == pytest.approx(-0.5) and poly[:, 0].max() == pytest.approx(0.5)
    assert poly[:, 1].min() == pytest.approx(-0.5)
    assert poly[:, 1].max() == pytest.approx(0.5 + 1.0 / math.tan(math.radians(30)))
    core = shrink(poly)
    assert np.ptp(core[:, 0]) == pytest.approx(0.7 * np.ptp(poly[:, 0]))


def test_the_sun_must_be_above_the_horizon() -> None:
    with pytest.raises(ValueError, match="horizon"):
        shadow_footprint(Box("b", 0, 0.5, 0, 0.5, 0.5, 0.5, 0), (0.0, 0.1, 1.0))


def test_a_present_shadow_passes_dm1a_and_no_ghost_passes_dm1b(tmp_path: Path) -> None:
    capture = _capture(tmp_path, (1.0, 1.8, -1.0))
    verdict = evaluate_shadows(capture, spec=SPEC, goal=GOAL, catalogue=CAT, trace=_trace(1.0, 1.5))
    [sample] = verdict.casters
    assert sample.status == "measured" and sample.support_px >= 200
    assert sample.presence is not None and sample.presence > 0.95
    assert (
        verdict.dm1a_passed is True and verdict.dm1b_passed is True and verdict.unmeasured() == []
    )


def test_a_missing_shadow_fails_dm1a(tmp_path: Path) -> None:  # D1: the robot's shadow switched off
    capture = _capture(tmp_path, (1.0, 1.8, -1.0), draw_shadow=False)
    verdict = evaluate_shadows(capture, spec=SPEC, goal=GOAL, catalogue=CAT, trace=_trace(1.0, 1.5))
    assert verdict.dm1a_passed is False and verdict.dm1a_value == 0.0
    assert verdict.dm1a_failing() == ["jackal_0"]


def test_a_shadow_nothing_casts_fails_dm1b(tmp_path: Path) -> None:
    capture = _capture(tmp_path, (1.0, 1.8, -1.0), ghost=True)
    verdict = evaluate_shadows(capture, spec=SPEC, goal=GOAL, catalogue=CAT, trace=_trace(1.0, 1.5))
    assert verdict.dm1a_passed is True
    assert (
        verdict.dm1b_value is not None
        and verdict.dm1b_value > 0.02
        and verdict.dm1b_passed is False
    )


def test_a_shadow_too_small_to_measure_abstains(tmp_path: Path) -> None:
    capture = _capture(tmp_path, (1.0, 6.0, -25.0))  # 26 m away: the core footprint is a few pixels
    verdict = evaluate_shadows(capture, spec=SPEC, goal=GOAL, catalogue=CAT, trace=_trace(1.0, 1.5))
    [sample] = verdict.casters
    assert sample.status == "below_floor" and sample.presence is None
    assert verdict.dm1a_passed is None and verdict.unmeasured() == ["jackal_0"]


def test_no_capture_is_a_problem_not_a_verdict(tmp_path: Path) -> None:
    verdict = evaluate_shadows(
        tmp_path, spec=SPEC, goal=GOAL, catalogue=CAT, trace=_trace(1.0, 1.5)
    )
    assert verdict.dm1a_passed is None and verdict.dm1b_passed is None
    assert verdict.problems == ["no capture/frames.json"]


def test_a_shadow_inside_another_casters_shadow_is_overlapped_not_measured(tmp_path: Path) -> None:
    """Step (1): pixels inside another caster's footprint are removed; a robot standing in a wall's shadow abstains."""
    capture = _capture(tmp_path, (1.0, 1.8, -1.0), draw_shadow=False)
    frames = json.loads((capture / "frames.json").read_text())
    # a tall wall just west of the robot: its shadow (towards +z here) covers the robot's footprint
    frames["walls"] = [
        {
            "name": "walls/wall:0",
            "center": [1.0, 1.3, 1.0],
            "half_extents": [1.0, 1.3, 0.05],
            "yaw_deg": 0.0,
        }
    ]
    (capture / "frames.json").write_text(json.dumps(frames))
    verdict = evaluate_shadows(capture, spec=SPEC, goal=GOAL, catalogue=CAT, trace=_trace(1.0, 1.5))
    [sample] = verdict.casters
    assert sample.status == "overlapped" and verdict.dm1a_passed is None
    assert verdict.unmeasured() == ["jackal_0"]


# A chassis that floats 0.15 m above the floor between its wheels: its shadow starts 0.26 m beyond the robot's base with
# the sun 30 degrees up, so the catalogue box (floor to 0.25 m) over-covers it with lit floor (the Jackal on the yard).
SLAB = Obb("slab", (1.0, 0.22, 1.5), ((0.12, 0.0, 0.0), (0.0, 0.03, 0.0), (0.0, 0.0, 0.15)))


def test_the_catalogue_box_over_covers_a_floating_chassis_and_the_logged_parts_do_not(
    tmp_path: Path,
) -> None:
    eye = (1.0, 1.8, -1.0)
    boxed = evaluate_shadows(
        _capture(tmp_path / "box", eye, rendered=[SLAB]),
        spec=SPEC,
        goal=GOAL,
        catalogue=CAT,
        trace=_trace(1.0, 1.5),
    )
    parts = evaluate_shadows(
        _capture(tmp_path / "parts", eye, rendered=[SLAB], logged=[SLAB]),
        spec=SPEC,
        goal=GOAL,
        catalogue=CAT,
        trace=_trace(1.0, 1.5),
    )
    assert boxed.proxies == {"jackal_0": "box"} and parts.proxies == {"jackal_0": "parts"}
    assert boxed.dm1a_value is not None and boxed.dm1a_value < 0.6  # a clean robot would fail
    assert parts.dm1a_value is not None and parts.dm1a_value > 0.95 and parts.dm1a_passed is True
    assert parts.summary()["proxies"] == {"jackal_0": "parts"}


def test_a_shadow_switched_off_still_fails_with_the_parts_proxy(tmp_path: Path) -> None:  # D1
    capture = _capture(tmp_path, (1.0, 1.8, -1.0), draw_shadow=False, logged=[SLAB])
    verdict = evaluate_shadows(capture, spec=SPEC, goal=GOAL, catalogue=CAT, trace=_trace(1.0, 1.5))
    assert verdict.dm1a_value == 0.0 and verdict.dm1a_failing() == ["jackal_0"]


def test_a_part_reaching_beyond_the_catalogue_box_is_excused_from_dm1b(tmp_path: Path) -> None:
    mast = Obb(
        "mast", (1.0, 0.6, 1.5), ((0.1, 0.0, 0.0), (0.0, 0.6, 0.0), (0.0, 0.0, 0.1))
    )  # 1.2 m tall
    eye = (1.0, 3.0, -2.0)
    unexcused = evaluate_shadows(
        _capture(tmp_path / "box", eye, rendered=[SLAB, mast]),
        spec=SPEC,
        goal=GOAL,
        catalogue=CAT,
        trace=_trace(1.0, 1.5),
    )
    excused = evaluate_shadows(
        _capture(tmp_path / "parts", eye, rendered=[SLAB, mast], logged=[SLAB, mast]),
        spec=SPEC,
        goal=GOAL,
        catalogue=CAT,
        trace=_trace(1.0, 1.5),
    )
    assert unexcused.dm1b_value is not None and excused.dm1b_value is not None
    assert excused.dm1b_value == 0.0 < unexcused.dm1b_value


def test_corners_below_the_floor_are_lifted_onto_it() -> None:
    # a wheel's box turned 45 degrees about its axle dips under the floor; what is under the floor casts nothing
    r = 0.098 / math.sqrt(2)
    wheel = Obb("wheel", (0.0, 0.098, 0.0), ((0.02, 0.0, 0.0), (0.0, r, r), (0.0, -r, r)))
    poly = shadow_footprint(wheel, SUN)
    corners = wheel.corners()
    assert corners[:, 1].min() < 0
    lifted = corners.copy()
    lifted[:, 1] = np.maximum(lifted[:, 1], 0.0)
    expected = lifted[:, [0, 2]] + (-lifted[:, 1] / SUN[1])[:, None] * np.array([SUN[0], SUN[2]])
    assert poly[:, 1].min() == pytest.approx(expected[:, 1].min())
    assert poly[:, 1].max() == pytest.approx(expected[:, 1].max())


# A cart east of the robot whose shadow is rendered: in DM1b's set when its cast_shadows is on, its occluder when off.
CART = Box("cart_01", 2.2, 0.5, 2.0, 0.6, 0.5, 0.6, 0.0)


def _spec_with_cart(cast: str) -> SceneSpec:
    doc = SPEC.model_dump(mode="json")
    doc["objects"]["cart_01"]["render"]["cast_shadows"] = cast
    return SceneSpec.model_validate(doc)


def test_dm1b_names_the_body_outside_its_set_whose_footprint_covers_the_ghost(
    tmp_path: Path,
) -> None:
    """D4's DM1b party (study2_design_proposals.md §1.4): a shadow rendered where a body whose cast_shadows is off
    stands is a ghost, and that body is its occluder; with the flag on, the same shadow is excused."""
    capture = _capture(tmp_path, (1.0, 1.8, -1.0), others=(CART,))
    trace = _trace(1.0, 1.5, CART)
    off = evaluate_shadows(
        capture, spec=_spec_with_cart("off"), goal=GOAL, catalogue=CAT, trace=trace
    )
    assert off.dm1b_passed is False and off.dm1a_passed is True
    [sample] = off.ghosts
    assert sample.occluder == "cart_01" and 2 * sample.occluder_px > sample.ghost_px > 0
    assert off.dm1b_occluder() == "cart_01"
    assert (
        ghost_occluder(capture, spec=_spec_with_cart("off"), catalogue=CAT, trace=trace)
        == "cart_01"
    )
    on = evaluate_shadows(
        capture, spec=_spec_with_cart("on"), goal=GOAL, catalogue=CAT, trace=trace
    )
    assert on.dm1b_value == 0.0 and on.dm1b_occluder() is None
    assert on.summary() | {"dm1b_value": None} == off.summary() | {
        "dm1b_value": None,
        "dm1b_passed": True,
    }


def test_a_ghost_no_body_covers_has_no_occluder(tmp_path: Path) -> None:
    """D17's shadows-only proxy has no spec entry: its ghost is unattributed, even with an off body in the frame."""
    capture = _capture(tmp_path, (1.0, 1.8, -1.0), ghost=True)
    trace = _trace(1.0, 1.5, CART)
    verdict = evaluate_shadows(
        capture, spec=_spec_with_cart("off"), goal=GOAL, catalogue=CAT, trace=trace
    )
    assert verdict.dm1b_passed is False and verdict.dm1b_occluder() is None
    assert verdict.ghosts[0].occluder is None and verdict.ghosts[0].occluder_px == 0


def test_the_occluder_must_cover_most_of_the_ghost(tmp_path: Path) -> None:
    """The off cart's shadow and a larger ghost nothing casts in one sample: the cart covers under half, so none."""
    capture = _capture(tmp_path, (1.0, 1.8, -1.0), others=(CART,), ghost=True)
    trace = _trace(1.0, 1.5, CART)
    verdict = evaluate_shadows(
        capture, spec=_spec_with_cart("off"), goal=GOAL, catalogue=CAT, trace=trace
    )
    [sample] = verdict.ghosts
    assert (
        0 < 2 * len_px(capture, CART) <= sample.ghost_px
    )  # the premise: the cart's shadow is the smaller part
    assert sample.occluder is None and verdict.dm1b_occluder() is None


def len_px(capture: Path, box: Box) -> int:
    """The pixels of ``box``'s floor shadow in the capture's one probe."""
    frame = json.loads((capture / "frames.json").read_text())["samples"][0]
    view = np.array(frame["world_to_camera"]).reshape(4, 4)
    proj = np.array(frame["projection"]).reshape(4, 4)
    poly = _to_pixels(shadow_footprint(box, SUN), view, proj, W, H, 0.05)
    assert poly is not None
    image = Image.new("1", (W, H), 0)
    ImageDraw.Draw(image).polygon([tuple(p) for p in poly], fill=1)
    return int(np.asarray(image, dtype=bool).sum())
