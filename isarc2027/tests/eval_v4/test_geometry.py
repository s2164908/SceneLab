import math
from pathlib import Path

import numpy as np
import pytest

from eval_v4.devset import entries_of, load_records
from eval_v4.evidence import GroundPiece, Part, read_evidence
from eval_v4.geometry import (
    BOX, CAPSULE, SPHERE, UNSIZED, box_collider, box_in_polygon, bridge_decks, candidate_pairs, capsule_collider,
    center_of_mass, collider_in_polygon, collider_tracks, collider_volume, convex_hull, distance_to_polygon_edges,
    find_supports, footprint, footprint_overlaps_polygon, footprint_within_polygon, ground_surfaces, on_deck,
    part_collider, penetration, point_in_polygon, point_polygon_margin, polygon_relation, quat_to_matrix,
    quats_to_matrices, separation, sphere_collider, top_surfaces, track_center_of_mass, world_colliders, yaw_matrix,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "evidence_min"
S2 = math.sqrt(2.0)
SQUARE = np.array([[0.0, 0.0], [4.0, 0.0], [4.0, 4.0], [0.0, 4.0]])
TOL = 0.02  # how far a surface may stand above the lowest point and still count as at it (a test value)


@pytest.fixture(scope="module")
def evidence():
    return read_evidence(FIXTURE)


def quat_yaw(degrees):
    h = math.radians(degrees) / 2
    return (0.0, math.sin(h), 0.0, math.cos(h))


def part(ctype="BoxCollider", **kw):
    base = dict(body_id="b", actor_id="a", part_id="p", attributed=True, collider_index=0, collider_path=".",
                collider_type=ctype, offset=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0, 1.0))
    return Part(**{**base, **kw})


# ---- rotations and poses --------------------------------------------------------------------------

def test_quaternion_to_matrix():
    assert np.allclose(quat_to_matrix((0, 0, 0, 1)), np.eye(3))
    assert np.allclose(quat_to_matrix(quat_yaw(90)) @ [1, 0, 0], [0, 0, -1])  # the standard rotation about +y
    assert np.allclose(quat_to_matrix(quat_yaw(37)), yaw_matrix(37))
    assert np.allclose(quat_to_matrix((0, 0, 0, 5)), np.eye(3))  # normalised
    r = quat_to_matrix((0.3, -0.5, 0.2, 0.7))
    assert np.allclose(r @ r.T, np.eye(3)) and np.isclose(np.linalg.det(r), 1.0)


def test_part_collider_composes_part_pose_offset_and_relative_rotation():
    p = part(offset=(0.1, 0.0, 0.0), rotation=quat_yaw(15), size=(0.5, 0.4, 0.3))
    c = part_collider(p, (2.0, 0.2, 3.0), quat_yaw(30))
    assert c.shape == BOX and not c.approx
    assert np.allclose(c.center, [2.0 + 0.1 * math.cos(math.radians(30)), 0.2, 3.0 - 0.1 * math.sin(math.radians(30))])
    assert np.allclose(c.rotation, yaw_matrix(45))
    assert np.allclose(c.half_extents, [0.25, 0.2, 0.15])


def test_capsule_collider_axis_follows_the_part_rotation():
    p = part("CapsuleCollider", radius=0.06, height=2.0, axis=1)
    c = part_collider(p, (0.0, 0.06, 2.0), (0.0, 0.0, -2 ** -0.5, 2 ** -0.5))
    a, b = c.segment()
    assert c.shape == CAPSULE and np.allclose(sorted([a[0], b[0]]), [-0.94, 0.94], atol=1e-9)
    assert np.allclose(a[[1, 2]], [0.06, 2.0]) and np.isclose(c.radius, 0.06)
    assert np.allclose(c.aabb()[0], [-1.0, 0.0, 1.94]) and np.allclose(c.aabb()[1], [1.0, 0.12, 2.06])


def test_short_capsule_is_a_sphere():
    c = capsule_collider((0, 0, 0), 0.5, 0.8)
    assert c.half_segment == 0.0


def test_wheel_is_an_approximate_sphere_and_mesh_needs_a_size():
    wheel = part_collider(part("WheelCollider", radius=0.3), (0, 1, 0), (0, 0, 0, 1))
    assert wheel.shape == SPHERE and wheel.approx and "Wheel" in wheel.note
    mesh = part("MeshCollider", part_id="wheel_rr")
    bare = part_collider(mesh, (0, 0, 0), (0, 0, 0, 1))
    assert bare.shape == UNSIZED and not bare.sized and bare.approx
    sized = part_collider(mesh, (0, 0, 0), (0, 0, 0, 1), mesh_extents={("b", "wheel_rr"): (0.1, 0.2, 0.3)})
    assert sized.shape == BOX and sized.approx and np.allclose(sized.half_extents, [0.05, 0.1, 0.15])
    by_index = part_collider(mesh, (0, 0, 0), (0, 0, 0, 1), mesh_extents={("b", "wheel_rr", 0): (1, 1, 1)})
    assert np.allclose(by_index.half_extents, 0.5)
    other = part_collider(part("OtherCollider"), (0, 0, 0), (0, 0, 0, 1))
    assert not other.sized and "unknown collider type" in other.note


def test_world_colliders_of_the_fixture(evidence):
    cs = world_colliders(evidence.manifest, evidence.telemetry, evidence.telemetry.t0_index)
    assert cs.skipped == () and cs.unsized == []
    by = {(c.body_id, c.part_id): c for c in cs.colliders}
    # the ground body is posed from its two slabs, not from its single pad part
    assert [c.collider_index for c in cs.of_body("ground")] == [0, 1] and all(c.ground for c in cs.of_body("ground"))
    assert np.allclose(by[("ball", "ball")].center, [0.0, 1.05, 0.0]) and by[("ball", "ball")].shape == SPHERE
    pipe = by[("pipe", "pipe")]
    assert np.argmax(np.abs(pipe.rotation[:, pipe.axis])) == 0  # the manifest says collider_axis "x"
    assert np.allclose(by[("crate", "top")].rotation, yaw_matrix(45), atol=1e-4)
    assert np.allclose(by[("hazard_1", "bridge:hazard_1")].center, [0.0, -0.05, 24.0])  # via the (hazard_1, body) row
    assert not cs.of_body("hazard_0")
    later = world_colliders(evidence.manifest, evidence.telemetry, 4)
    assert later.of_body("ball")[0].center[1] == pytest.approx(1.0482)


def test_world_colliders_reports_what_it_cannot_pose(evidence):
    cs = world_colliders(evidence.manifest.bodies, evidence.sub_episode("control").telemetry, 2)
    reasons = {(s.body_id, s.part_id): s.reason for s in cs.skipped}
    assert reasons[("ball", "ball")].startswith("no telemetry row") and ("ground", "pad") not in reasons
    cs = world_colliders(evidence.manifest.control_bodies, evidence.sub_episode("control").telemetry, 2)
    assert cs.skipped == () and len(cs.colliders) == 2  # the two slabs
    child = part(attributed=False, collider_path="x/y", size=(1, 1, 1))
    from eval_v4.evidence import Body
    body = Body("odd", "bodies", "static", (0, 0, 0), (0, 0, 0), 0.0, (child,))
    assert "child transform" in world_colliders([body], evidence.telemetry, 0).skipped[0].reason


# ---- penetration: boxes ----------------------------------------------------------------------------

def unit_box(center, rotation=None, half=(0.5, 0.5, 0.5)):
    return box_collider(center, half, rotation)


def test_axis_aligned_boxes_depth_and_normal():
    p = penetration(unit_box((0, 0, 0)), unit_box((0.8, 0.1, 0.2)))
    assert p.status == "ok" and p.method == "sat_obb" and not p.approx and p.overlapping
    assert p.depth == pytest.approx(0.2) and np.allclose(p.normal, [-1, 0, 0])
    q = penetration(unit_box((0.8, 0.1, 0.2)), unit_box((0, 0, 0)))
    assert q.depth == pytest.approx(0.2) and np.allclose(q.normal, [1, 0, 0])


def test_touching_and_separated_boxes_do_not_overlap():
    for x in (1.0, 1.5):
        p = penetration(unit_box((0, 0, 0)), unit_box((x, 0, 0)))
        assert p.depth == 0.0 and p.normal is None and not p.overlapping


def test_rotated_box_overlap_uses_the_rotated_faces():
    diamond = yaw_matrix(45)
    # corner of the diamond reaches into the cube: along (1,0,1)/sqrt2 the depth is 0.5 + sqrt2/2 - 1.6/sqrt2
    p = penetration(unit_box((0, 0, 0)), unit_box((0.8, 0, 0.8), diamond))
    assert p.depth == pytest.approx(0.5 + S2 / 2 - 1.6 / S2)
    assert np.allclose(p.normal, np.array([-1, 0, -1]) / S2)


def test_rotated_box_beside_the_corner_does_not_overlap_although_the_aabbs_do():
    a, b = unit_box((0, 0, 0)), unit_box((1.1, 0, 1.1), yaw_matrix(45))
    (alo, ahi), (blo, bhi) = a.aabb(), b.aabb()
    assert np.all(alo <= bhi) and np.all(blo <= ahi)  # an axis-aligned test would call this a hit
    assert penetration(a, b).depth == 0.0


def test_crossing_bars_depth_along_the_common_normal():
    bar_x = box_collider((0, 0, 0), (1.0, 0.1, 0.1))
    bar_z = box_collider((0, 0.15, 0), (0.1, 0.1, 1.0))
    assert penetration(bar_x, bar_z).depth == pytest.approx(0.05)


def test_random_box_pairs_depth_is_the_minimal_separating_push():
    rng = np.random.default_rng(7)
    overlapping = cross_axis_won = 0
    for _ in range(80):
        def random_box(center):
            return box_collider(center, rng.uniform(0.2, 1.0, 3), quat_to_matrix(rng.normal(size=4)))

        a, b = random_box(np.zeros(3)), random_box(rng.uniform(-0.8, 0.8, 3))
        p = penetration(a, b)
        if not p.overlapping:
            continue
        overlapping += 1
        n = p.normal
        moved = lambda d: box_collider(a.center + n * d, a.half_extents, a.rotation)  # noqa: E731
        assert penetration(moved(p.depth + 1e-6), b).depth == 0.0  # pushing out by depth separates ...
        assert penetration(moved(p.depth - 1e-4), b).depth > 0.0  # ... and a little less does not
        dirs = rng.normal(size=(4000, 3))
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        reach = lambda c, d: np.abs(d @ c.rotation) @ c.half_extents  # noqa: E731
        overlap = reach(a, dirs) + reach(b, dirs) - np.abs(dirs @ (b.center - a.center))
        assert overlap.min() >= p.depth - 1e-9  # no sampled direction separates the boxes with a shorter push
        faces = [a.rotation[:, i] for i in range(3)] + [b.rotation[:, i] for i in range(3)]
        face_depth = min(float(reach(a, f) + reach(b, f) - abs(f @ (b.center - a.center))) for f in faces)
        cross_axis_won += face_depth > p.depth + 1e-9
    assert overlapping > 20 and cross_axis_won > 0  # some pairs are decided by an edge-edge axis


def test_penetration_is_symmetric():
    a, b = unit_box((0, 0, 0), yaw_matrix(20)), unit_box((0.7, 0.2, 0.1), yaw_matrix(-33))
    assert penetration(a, b).depth == pytest.approx(penetration(b, a).depth)
    assert np.allclose(penetration(a, b).normal, -penetration(b, a).normal)


# ---- penetration: spheres and capsules -------------------------------------------------------------

def test_sphere_sphere():
    a, b = sphere_collider((0, 0, 0), 0.5), sphere_collider((0.8, 0, 0), 0.5)
    p = penetration(a, b)
    assert p.method == "sphere_capsule" and p.depth == pytest.approx(0.2) and np.allclose(p.normal, [-1, 0, 0])
    assert penetration(a, sphere_collider((1.0, 0, 0), 0.5)).depth == 0.0


def test_sphere_against_a_box():
    box = unit_box((0, 0, 0))
    face = penetration(sphere_collider((0, 0.9, 0), 0.5), box)
    assert face.method == "capsule_box" and face.depth == pytest.approx(0.1) and np.allclose(face.normal, [0, 1, 0])
    corner = penetration(sphere_collider((1.0, 1.0, 1.0), 1.0), box)  # corner at distance sqrt(3)/2 from the centre
    assert corner.depth == pytest.approx(1.0 - math.sqrt(3) / 2) and np.allclose(corner.normal, np.ones(3) / math.sqrt(3))
    deep = penetration(sphere_collider((0.1, 0.0, 0.3), 0.25), box)  # centre inside; faces are 0.4 (x), 0.5 (y), 0.2 (z) away
    assert deep.depth == pytest.approx(0.25 + 0.2) and np.allclose(deep.normal, [0, 0, 1])
    flipped = penetration(box, sphere_collider((0, 0.9, 0), 0.5))
    assert flipped.depth == pytest.approx(0.1) and np.allclose(flipped.normal, [0, -1, 0])


def test_sphere_against_a_rotated_box():
    box = unit_box((0, 0, 0), yaw_matrix(45))
    # the diamond's corner points along +x at 0.5*sqrt2 = 0.7071
    p = penetration(sphere_collider((0.9, 0, 0), 0.3), box)
    assert p.depth == pytest.approx(0.3 - (0.9 - S2 / 2))
    assert penetration(sphere_collider((0.9, 0, 0), 0.15), box).depth == 0.0


def test_capsule_capsule():
    a = capsule_collider((0, 0, 0), 0.1, 2.0, 0)  # along x
    b = capsule_collider((0, 0.15, 0), 0.1, 2.0, 2)  # along z, crossing above
    p = penetration(a, b)
    assert p.depth == pytest.approx(0.05) and np.allclose(p.normal, [0, -1, 0])
    parallel = penetration(a, capsule_collider((0, 0.15, 0), 0.1, 2.0, 0))
    assert parallel.depth == pytest.approx(0.05)
    crossing = penetration(a, capsule_collider((0, 0, 0), 0.1, 2.0, 2))
    assert crossing.depth == pytest.approx(0.2) and abs(abs(crossing.normal[1]) - 1.0) < 1e-9
    assert penetration(a, capsule_collider((3.0, 0, 0), 0.1, 1.0, 2)).depth == 0.0
    assert penetration(sphere_collider((0.5, 0.15, 0), 0.1), a).depth == pytest.approx(0.05)


def test_capsule_resting_on_a_slab():
    ground = box_collider((0, -0.05, 0), (5.0, 0.05, 5.0))
    pipe = capsule_collider((0, 0.05, 0), 0.06, 2.0, 0)
    p = penetration(pipe, ground)
    assert p.depth == pytest.approx(0.01) and np.allclose(p.normal, [0, 1, 0])
    assert penetration(capsule_collider((0, 0.06, 0), 0.06, 2.0, 0), ground).depth == pytest.approx(0.0, abs=1e-9)

def test_capsule_through_a_wall_is_freed_by_the_cheapest_slide():
    wall = box_collider((1.0, 0.0, 0.0), (0.1, 2.0, 2.0))  # x 0.9 .. 1.1
    # the core runs x = -0.75 .. 1.15 through the wall; the capsule spans x = -0.8 .. 1.2, so sliding it back
    # along its own axis by 1.2 - 0.9 = 0.3 frees it (leaving sideways would take 2.05)
    skewered = capsule_collider((0.2, 0.0, 0.0), 0.05, 2.0, 0)
    p = penetration(skewered, wall)
    assert p.depth == pytest.approx(0.3) and np.allclose(p.normal, [-1, 0, 0])
    assert penetration(wall, skewered).depth == pytest.approx(0.3)
    freed = capsule_collider((0.2 - 0.3 - 1e-6, 0.0, 0.0), 0.05, 2.0, 0)
    assert penetration(freed, wall).depth == 0.0
    # only the tip is in the wall: the capsule spans x = -1.0 .. 0.9 + 0.05, so 0.05 of it is inside
    tip = capsule_collider((-0.05, 0.0, 0.0), 0.05, 2.0, 0)
    assert penetration(tip, wall).depth == pytest.approx(0.05) and np.allclose(penetration(tip, wall).normal, [-1, 0, 0])


def test_capsule_inside_a_box_and_a_tilted_capsule():
    box = unit_box((0, 0, 0))
    inside = capsule_collider((0, 0, 0), 0.1, 0.6, 1)  # core y = -0.2 .. 0.2, entirely inside the box
    assert penetration(inside, box).depth == pytest.approx(0.1 + 0.5)  # out through a side face, not an end
    tilted = capsule_collider((0, 1.0, 0), 0.1, 1.0, 1, quat_to_matrix((0.0, 0.0, math.sin(0.3), math.cos(0.3))))
    assert penetration(tilted, box).depth == 0.0


def _reference_core_depth(swept, box, samples=4001):
    """The shortcut 'radius minus the box signed distance at the deepest core point', by dense sampling."""
    a, b = swept.segment()
    pts = a + np.linspace(0, 1, samples)[:, None] * (b - a)
    q = np.abs((pts - box.center) @ box.rotation) - box.half_extents
    sd = np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(axis=1), 0)
    return max(0.0, swept.radius - sd.min())


def test_core_inside_a_block_leaves_along_the_axis_when_that_is_cheaper():
    block = box_collider((0, 0, 0), (0.3, 2.0, 2.0))  # a slab only 0.6 thick in x
    inside = capsule_collider((0.05, 0, 0), 0.05, 0.5, 0)  # core x = -0.15 .. 0.25 inside; capsule x = -0.2 .. 0.3
    p = penetration(inside, block)
    # out through the +x face the capsule must move until x_min = 0.3: 0.3 - (-0.2) = 0.5; sideways needs 2.05
    assert p.depth == pytest.approx(0.5) and np.allclose(p.normal, [1, 0, 0])
    assert _reference_core_depth(inside, block) == pytest.approx(0.05 + 0.3)  # the shortcut (core point x = 0) stops short
    assert penetration(capsule_collider((0.05 + 0.5 + 1e-6, 0, 0), 0.05, 0.5, 0), block).depth == 0.0
    assert penetration(capsule_collider((0.05 + 0.5 - 1e-4, 0, 0), 0.05, 0.5, 0), block).depth > 0.0


def test_shallow_grazes_agree_with_the_core_point_shortcut():
    ground = box_collider((0, -0.05, 0), (5.0, 0.05, 5.0))
    tilt = quat_to_matrix((0.0, 0.0, math.sin(0.02), math.cos(0.02)))  # 0.04 rad about z: the -x end is lower
    cases = [
        (capsule_collider((0, 0.05, 0), 0.06, 2.0, 0), 0.01),  # lying flat, 0.01 in
        (capsule_collider((0, 0.0376 + 0.055, 0), 0.06, 2.0, 0, tilt), 0.005),  # only the low end grazes
        (capsule_collider((0, 0.059, 0.4), 0.06, 1.0, 2), 0.001),  # lying along z
        (sphere_collider((1.0, 0.04, 2.0), 0.05), 0.01),
    ]
    for c, expected in cases:
        assert penetration(c, ground).depth == pytest.approx(expected, abs=1e-4)
        assert penetration(c, ground).depth == pytest.approx(_reference_core_depth(c, ground), abs=1e-6)
    cube = box_collider((0, 0, 0), (0.5, 0.5, 0.5))
    rod = capsule_collider((0.6, 0.6, 0.0), 0.2, 1.0, 2)  # lying along z beside the edge x = y = 0.5
    assert penetration(rod, cube).depth == pytest.approx(0.2 - math.hypot(0.1, 0.1))
    assert penetration(rod, cube).depth == pytest.approx(_reference_core_depth(rod, cube), abs=1e-6)
    assert np.allclose(penetration(rod, cube).normal, [1 / S2, 1 / S2, 0])


def test_random_capsule_box_pairs_depth_is_the_minimal_separating_push():
    rng = np.random.default_rng(11)
    overlapping = beyond_shortcut = 0
    for _ in range(150):
        box = box_collider(np.zeros(3), rng.uniform(0.2, 1.0, 3), quat_to_matrix(rng.normal(size=4)))
        cap = capsule_collider(rng.uniform(-0.7, 0.7, 3), rng.uniform(0.03, 0.3), rng.uniform(0.3, 2.5),
                               int(rng.integers(3)), quat_to_matrix(rng.normal(size=4)))
        p = penetration(cap, box)
        shortcut = _reference_core_depth(cap, box)
        if not p.overlapping:
            assert shortcut <= 1e-6  # the shortcut finds no contact either
            continue
        overlapping += 1
        assert p.depth >= shortcut - 1e-6  # never smaller than the shortcut
        beyond_shortcut += p.depth > shortcut + 1e-6
        n = p.normal
        moved = lambda d: capsule_collider(cap.center + n * d, cap.radius, 2 * (cap.half_segment + cap.radius),  # noqa: E731
                                           cap.axis, cap.rotation)
        assert penetration(moved(p.depth + 1e-6), box).depth == 0.0  # pushing out by depth separates ...
        assert penetration(moved(p.depth - 1e-4), box).depth > 0.0  # ... and a little less does not
        dirs = rng.normal(size=(4000, 3))
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        cap_reach = np.abs(dirs @ cap.rotation[:, cap.axis]) * cap.half_segment + cap.radius
        box_reach = np.abs(dirs @ box.rotation) @ box.half_extents
        overlap = cap_reach + box_reach - np.abs(dirs @ (cap.center - box.center))
        assert overlap.min() >= p.depth - 1e-9  # no sampled direction separates them with a shorter push
    assert overlapping > 30 and beyond_shortcut > 0  # the shortcut is too small for some overlapping pairs


def test_unsized_pair_is_not_a_clean_bill():
    unsized = part_collider(part("MeshCollider"), (0, 0, 0), (0, 0, 0, 1))
    p = penetration(unsized, unit_box((0, 0, 0)))
    assert p.status == "unsized" and p.depth is None and not p.overlapping and p.approx


def test_approx_flag_propagates():
    wheel = part_collider(part("WheelCollider", radius=0.3), (0, 0.1, 0), (0, 0, 0, 1))
    assert penetration(wheel, box_collider((0, -0.05, 0), (5, 0.05, 5))).approx


def test_candidate_pairs_skip_the_same_body_and_far_pairs():
    near_a = box_collider((0, 0, 0), (1, 1, 1), body_id="a")
    near_a2 = box_collider((1.5, 0, 0), (1, 1, 1), body_id="a")  # same body: never paired with near_a
    near_b = box_collider((0.5, 0, 0), (1, 1, 1), body_id="b")
    far = box_collider((50, 0, 0), (1, 1, 1), body_id="c")
    unsized = part_collider(part("MeshCollider"), (0, 0, 0), (0, 0, 0, 1))
    colliders = [near_a, near_a2, near_b, far, unsized]
    assert sorted(candidate_pairs(colliders)) == [(0, 2), (1, 2)]
    assert sorted(candidate_pairs(colliders, margin=100.0)) == [(0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
    assert list(candidate_pairs([near_a])) == []


# ---- polygons -------------------------------------------------------------------------------------

def test_point_in_polygon():
    assert point_in_polygon((2, 2), SQUARE) and not point_in_polygon((5, 2), SQUARE)
    assert point_in_polygon((4, 2), SQUARE) and point_in_polygon((0, 0), SQUARE)  # the boundary counts
    assert not point_in_polygon((4.05, 2), SQUARE) and point_in_polygon((4.05, 2), SQUARE, tol=0.1)
    ell = np.array([[0, 0], [4, 0], [4, 1], [1, 1], [1, 4], [0, 4]], dtype=float)
    assert point_in_polygon((0.5, 3), ell) and not point_in_polygon((3, 3), ell)
    with pytest.raises(ValueError):
        point_in_polygon((0, 0), [[0, 0], [1, 1]])


def test_convex_hull():
    pts = [(0, 0), (2, 0), (2, 2), (0, 2), (1, 1), (1, 0), (2, 2)]
    hull = convex_hull(pts)
    assert len(hull) == 4 and set(map(tuple, hull)) == {(0, 0), (2, 0), (2, 2), (0, 2)}
    assert sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(hull, np.roll(hull, -1, axis=0))) > 0  # counter-clockwise
    assert len(convex_hull([(0, 0), (1, 1)])) == 2


def test_footprints():
    box = unit_box((2, 5, 2), yaw_matrix(45))
    fp = footprint(box)
    assert fp.radius == 0.0 and len(fp.core) == 4
    assert {(round(x, 9), round(z, 9)) for x, z in fp.core} == {
        (round(2 + dx, 9), round(2 + dz, 9)) for dx, dz in ((S2 / 2, 0), (-S2 / 2, 0), (0, S2 / 2), (0, -S2 / 2))}
    assert footprint(sphere_collider((1, 9, 2), 0.3)).radius == 0.3 and len(footprint(sphere_collider((1, 9, 2), 0.3)).core) == 1
    upright = footprint(capsule_collider((1, 1, 1), 0.2, 2.0, 1))
    lying = footprint(capsule_collider((1, 1, 1), 0.2, 2.0, 0))
    assert len(upright.core) == 1 and len(lying.core) == 2 and upright.radius == 0.2
    with pytest.raises(ValueError):
        footprint(part_collider(part("MeshCollider"), (0, 0, 0), (0, 0, 0, 1)))


def test_box_inside_the_polygon():
    rel = polygon_relation(unit_box((2, 1, 2)), SQUARE)
    assert rel.inside and not rel.touches_edge
    assert rel.edge_distance == pytest.approx(1.5) and rel.signed_distance == pytest.approx(1.5)
    assert collider_in_polygon(unit_box((2, 1, 2)), SQUARE) and box_in_polygon is collider_in_polygon
    assert distance_to_polygon_edges(unit_box((2, 1, 2)), SQUARE) == pytest.approx(1.5)


def test_box_straddling_an_edge_touches_it():
    rel = polygon_relation(unit_box((4.2, 1, 2)), SQUARE)
    assert rel.touches_edge and not rel.inside and rel.edge_distance == 0.0 and rel.signed_distance == 0.0
    assert not collider_in_polygon(unit_box((4.2, 1, 2)), SQUARE)


def test_box_outside_the_polygon_is_negative():
    rel = polygon_relation(unit_box((6.0, 1, 2)), SQUARE)  # its near face at x = 5.5, the edge at x = 4
    assert not rel.inside and not rel.touches_edge
    assert rel.edge_distance == pytest.approx(1.5) and rel.signed_distance == pytest.approx(-1.5)
    assert rel.edge_index == 1  # the edge from (4, 0) to (4, 4)


def test_rotated_box_corner_distance_to_an_edge():
    diamond = unit_box((6.0, 1, 2), yaw_matrix(45))  # corner towards -x at x = 6 - 0.7071
    assert distance_to_polygon_edges(diamond, SQUARE) == pytest.approx(2.0 - S2 / 2)


def test_sphere_and_capsule_clearance():
    assert distance_to_polygon_edges(sphere_collider((6.0, 1, 2), 0.5), SQUARE) == pytest.approx(1.5)
    assert distance_to_polygon_edges(sphere_collider((3.9, 1, 2), 0.5), SQUARE) == 0.0
    lying = capsule_collider((2, 0.3, 2), 0.3, 2.0, 0)  # along x, caps reach x = 1.0 and 3.0, z = 1.7 and 2.3
    assert distance_to_polygon_edges(lying, SQUARE) == pytest.approx(1.0)
    assert polygon_relation(lying, SQUARE).inside


def test_polygon_inside_the_footprint_counts_as_touching():
    big = unit_box((2, 0, 2), half=(5, 1, 5))
    rel = polygon_relation(big, SQUARE)
    assert rel.touches_edge and not rel.inside


def test_polygon_with_either_winding():
    clockwise = SQUARE[::-1]
    assert collider_in_polygon(unit_box((2, 1, 2)), clockwise)
    surfaces = ground_surfaces([GroundPiece((2, -0.05, 2), (4, 0.1, 4))])
    assert find_supports(unit_box((2, 0.5, 2)), surfaces, tolerance=TOL)


# ---- support surfaces -------------------------------------------------------------------------------

def slabs():
    """Ground with a pit: slabs x -8..-2 and 2..8 (z -5..5), top at y = 0; the strip -2 < x < 2 is a pit."""
    return ground_surfaces([GroundPiece((-5, -0.05, 0), (6, 0.1, 10)), GroundPiece((5, -0.05, 0), (6, 0.1, 10))])


def test_ground_surfaces_from_pieces_and_manifest(evidence):
    s = slabs()
    assert [x.source for x in s] == ["ground_piece:0", "ground_piece:1"] and s[0].height_at(-5, 0) == 0.0
    assert np.allclose(s[0].polygon, [[-8, -5], [-2, -5], [-2, 5], [-8, 5]])
    assert len(ground_surfaces(evidence.manifest)) == 2


def test_box_on_the_ground_has_a_support_with_a_gap():
    box = unit_box((5, 0.5, 0))  # bottom at y = 0
    (contact,) = find_supports(box, slabs(), tolerance=TOL)
    assert contact.surface.source == "ground_piece:1" and contact.gap == pytest.approx(0.0) and contact.point_inside
    hover = find_supports(unit_box((5, 0.53, 0)), slabs(), tolerance=TOL)
    assert hover[0].gap == pytest.approx(0.03)
    sunk = find_supports(unit_box((5, 0.49, 0)), slabs(), tolerance=TOL)
    assert sunk[0].gap == pytest.approx(-0.01)


def test_box_over_a_pit_has_no_support():
    assert find_supports(unit_box((0, 0.5, 0)), slabs(), tolerance=TOL) == []
    assert find_supports(sphere_collider((0, 0.5, 0), 0.5), slabs(), tolerance=TOL) == []


def test_box_straddling_the_pit_edge_is_supported_by_one_slab_but_its_centre_is_not():
    box = unit_box((1.6, 0.5, 0))  # x 1.1 .. 2.1: 0.1 m of it lies on the slab beyond x = 2
    (contact,) = find_supports(box, slabs(), tolerance=TOL)
    assert contact.surface.source == "ground_piece:1" and not contact.point_inside
    assert find_supports(box, slabs(), tolerance=TOL, point_xz=(2.05, 0))[0].point_inside


def test_rotated_box_footprint_is_used_for_support():
    diamond = unit_box((1.2, 0.5, 0), yaw_matrix(45))  # reach 0.7071: x 0.49 .. 1.91, still short of the slab at 2
    assert find_supports(diamond, slabs(), tolerance=TOL) == []
    assert len(find_supports(unit_box((1.3, 0.5, 0), yaw_matrix(45)), slabs(), tolerance=TOL)) == 1  # reaches x = 2.007


def test_sphere_and_capsule_supports():
    ball = sphere_collider((5, 0.05, 0), 0.05)
    assert find_supports(ball, slabs(), tolerance=TOL)[0].gap == pytest.approx(0.0)
    pipe = capsule_collider((5, 0.06, 0), 0.06, 2.0, 0)
    assert find_supports(pipe, slabs(), tolerance=TOL)[0].gap == pytest.approx(0.0)


def test_box_on_top_of_another_box():
    table = box_collider((5, 0.4, 0), (0.6, 0.4, 0.6), body_id="table", part_id="top")
    cup = box_collider((5, 0.8 + 0.1, 0), (0.1, 0.1, 0.1), body_id="cup", part_id="body")
    tops = top_surfaces([table, cup])
    assert [t.source for t in tops] == ["table/top#0", "cup/body#0"]
    assert tops[0].kind == "box_top" and tops[0].tilt_deg == pytest.approx(0.0) and tops[0].height_at(5, 0) == pytest.approx(0.8)
    contacts = find_supports(cup, slabs() + top_surfaces([table]), tolerance=TOL)
    by_kind = {c.surface.kind: c for c in contacts}
    assert by_kind["box_top"].gap == pytest.approx(0.0) and by_kind["box_top"].point_inside
    assert by_kind["ground_piece"].gap == pytest.approx(0.8)
    assert top_surfaces([table, cup], exclude_body_ids=["table"])[0].source.startswith("cup")


def test_surfaces_at_or_below_come_first_even_when_one_above_is_nearer():
    # a shelf board whose top stands 0.01 m above the box's lowest point, the ground 0.09 m below it
    board = box_collider((5, 0.05, 0), (1.0, 0.05, 1.0), body_id="board", part_id="top")  # top at y = 0.10
    box = box_collider((5, 0.19, 0), (0.1, 0.1, 0.1), body_id="box", part_id="b")  # lowest point y = 0.09
    # within the tolerance the board is at the box's bottom: it is the highest surface the box can rest on
    found = find_supports(box, slabs() + top_surfaces([board]), tolerance=TOL)
    assert [c.surface.kind for c in found] == ["box_top", "ground_piece"]
    assert found[0].gap == pytest.approx(-0.01) and found[0].at_or_below and found[1].gap == pytest.approx(0.09)
    # with a tolerance of 0 the board is only a surface that cuts into the box: the ground comes first, although
    # the board's |gap| is the smaller one
    strict = find_supports(box, slabs() + top_surfaces([board]), tolerance=0.0)
    assert [c.surface.kind for c in strict] == ["ground_piece", "box_top"]
    assert [c.at_or_below for c in strict] == [True, False] and strict[1].gap == pytest.approx(-0.01)


def test_below_surfaces_nearest_first_then_cutting_surfaces_nearest_first():
    low = box_collider((5, 0.2, 0), (2.0, 0.2, 2.0), body_id="low", part_id="t")  # top y = 0.4
    mid = box_collider((5, 0.55, 0), (2.0, 0.05, 2.0), body_id="mid", part_id="t")  # top y = 0.6
    high = box_collider((5, 1.0, 0), (2.0, 0.1, 2.0), body_id="high", part_id="t")  # top y = 1.1
    subject = box_collider((5, 0.9, 0), (0.1, 0.1, 0.1), body_id="s", part_id="b")  # lowest point y = 0.8
    surfaces = slabs() + top_surfaces([high, low, mid])
    found = find_supports(subject, surfaces, tolerance=TOL)
    assert [c.surface.body_id for c in found] == ["mid", "low", "", "high"]
    assert [c.at_or_below for c in found] == [True, True, True, False]
    assert [round(c.gap, 6) for c in found] == [0.2, 0.4, 0.8, -0.3]


def test_the_subjects_own_top_is_not_a_support_by_default():
    box = box_collider((5, 0.5, 0), (0.5, 0.5, 0.5), body_id="box", part_id="b")  # standing on the ground
    own = top_surfaces([box])
    assert own[0].body_id == "box"
    found = find_supports(box, slabs() + own, tolerance=TOL)
    assert [c.surface.kind for c in found] == ["ground_piece"] and found[0].gap == pytest.approx(0.0)
    both = find_supports(box, slabs() + own, tolerance=TOL, exclude_body_ids=())  # exclude nothing
    assert {c.surface.kind for c in both} == {"ground_piece", "box_top"}
    assert both[-1].surface.kind == "box_top" and both[-1].gap == pytest.approx(-1.0) and not both[-1].at_or_below
    other = find_supports(box, slabs() + own, tolerance=TOL, exclude_body_ids=["ground_piece_owner"])
    assert len(other) == 2  # an explicit exclusion list replaces the default


def test_a_floor_slab_is_never_excluded_by_an_empty_body_id():
    nameless = unit_box((5, 0.5, 0))  # body_id "" like the slabs
    assert len(find_supports(nameless, slabs(), tolerance=TOL)) == 1


@pytest.mark.parametrize("bad", [-0.01, math.nan, math.inf, "0.02", None])
def test_tolerance_must_be_a_finite_non_negative_number(bad):
    with pytest.raises(ValueError):
        find_supports(unit_box((5, 0.5, 0)), slabs(), tolerance=bad)


def test_point_polygon_margin_is_signed_distance_to_the_boundary():
    assert point_polygon_margin((2, 2), SQUARE) == pytest.approx(2.0)
    assert point_polygon_margin((3.5, 2), SQUARE) == pytest.approx(0.5)
    assert point_polygon_margin((5, 2), SQUARE) == pytest.approx(-1.0)
    assert point_polygon_margin((4, 2), SQUARE) == 0.0
    assert point_polygon_margin((2, 2), SQUARE[::-1]) == pytest.approx(2.0)


def test_tilted_box_top_is_a_tilted_plane():
    ramp = box_collider((0, 0, 0), (2.0, 0.1, 1.0), quat_to_matrix((0.0, 0.0, math.sin(0.1), math.cos(0.1))))  # 11.5 deg about z
    (top,) = top_surfaces([ramp])
    assert top.tilt_deg == pytest.approx(math.degrees(0.2), abs=1e-6)
    assert top.normal[1] > 0 and top.height_at(0, 0) == pytest.approx(0.1 / math.cos(0.2), abs=1e-9)
    assert top.height_at(1.0, 0) == pytest.approx(0.1 / math.cos(0.2) + math.tan(0.2), abs=1e-9)  # the slope
    assert top.height_at(1.0, 0.7) == pytest.approx(top.height_at(1.0, 0))  # level along z


def test_spheres_and_ground_slabs_offer_no_top_surface():
    ground = box_collider((0, -0.05, 0), (5, 0.05, 5), ground=True)
    assert top_surfaces([sphere_collider((0, 0, 0), 1), capsule_collider((0, 0, 0), 0.1, 1), ground]) == []


def test_fixture_ball_is_over_the_pit(evidence):
    cs = world_colliders(evidence.manifest, evidence.telemetry, evidence.telemetry.t0_index)
    ball = cs.of_body("ball")[0]
    assert find_supports(ball, ground_surfaces(evidence.manifest), tolerance=TOL) == []  # x = 0 lies in -2 < x < 2


# ---- real evidence (skipped when absent) ----------------------------------------------------------------

def _real_entry(experiment, humanoid):
    for record in load_records(experiments=[experiment]):
        for entry in entries_of(record):
            path = entry.evidence_path
            if path.is_dir() and (path / "telemetry" / "actors.csv").exists() \
                    and (path / "humanoid_steps.jsonl").exists() == humanoid:
                return entry
    return None


def test_real_stage31_pipe_and_ground_geometry():
    entry = None
    for record in load_records(experiments=["stage31"]):
        for e in entries_of(record):
            if e.task_id == "s31-c1" and e.evidence_path.is_dir():
                entry = e
    if entry is None:
        pytest.skip("evidence not mounted")
    ev = read_evidence(entry.evidence_path)
    cs = world_colliders(ev.manifest, ev.telemetry, ev.telemetry.t0_index)
    assert cs.skipped == ()
    # the pipe lies along the world axis the build manifest records, resting on the slab
    for body in ev.manifest.bodies:
        axis = body.raw.get("collider_axis")
        if axis:
            (pipe,) = [c for c in cs.of_body(body.id) if c.shape == CAPSULE]
            assert "xyz"[int(np.argmax(np.abs(pipe.rotation[:, pipe.axis])))] == axis
            assert pipe.min_y == pytest.approx(0.0, abs=2e-3)
    ground = ground_surfaces(ev.manifest)
    assert len(ground) == 1 and ground[0].height_at(0, 0) == pytest.approx(0.0, abs=1e-6)
    assert all(penetration(cs.colliders[i], cs.colliders[j]).depth < 0.02 for i, j in candidate_pairs(cs.colliders))
    gaps = {c.body_id: find_supports(c, ground, tolerance=TOL)[0].gap for c in cs.colliders if not c.ground}
    assert gaps["steel_pipe"] == pytest.approx(0.0, abs=0.01)
    # the ball is held at the declared drop height above the pad until t = 0
    assert gaps["pvc_ball_v1"] == pytest.approx(ev.job.goal["parameters"]["drop_height_m"], abs=0.01)


def test_real_site_humanoid_geometry():
    entry = _real_entry("site", True)
    if entry is None:
        pytest.skip("evidence not mounted")
    ev = read_evidence(entry.evidence_path)
    cs = world_colliders(ev.manifest, ev.telemetry, ev.telemetry.t0_index)
    assert cs.skipped == () and len(cs.of_body("humanoid")) >= 10
    humanoid = [c for c in cs.of_body("humanoid") if c.sized]
    assert min(c.min_y for c in humanoid) == pytest.approx(0.0, abs=0.01)  # the feet stand on the ground


# ---- poses over a whole episode ------------------------------------------------------------------------

def test_batch_quaternions_match_the_single_conversion():
    q = np.array([[0.3, -0.5, 0.2, 0.7], [0.0, 0.0, 0.0, 5.0], [*quat_yaw(33)]])
    batch = quats_to_matrices(q)
    assert batch.shape == (3, 3, 3)
    for i in range(3):
        assert np.allclose(batch[i], quat_to_matrix(q[i]))
    assert quats_to_matrices([0.0, 0.0, 0.0, 1.0]).shape == (3, 3)


def test_tracks_agree_with_the_per_frame_colliders(evidence):
    parts = [p for b in evidence.manifest.bodies if b.id in ("ball", "crate", "pipe", "hazard_1") for p in b.parts]
    tracks = collider_tracks(parts, evidence.telemetry)
    assert tracks.skipped == () and [t.shape for t in tracks.tracks] == [SPHERE, BOX, CAPSULE, BOX]
    for k in range(evidence.telemetry.frame_count):
        by = {(c.body_id, c.part_id): c for c in world_colliders(evidence.manifest, evidence.telemetry, k).colliders}
        for track in tracks.tracks:
            c = by[(track.part.body_id, track.part.part_id)]
            lo, hi = c.aabb()
            assert np.allclose(track.center[k], c.center) and np.allclose(track.rotation[k], c.rotation)
            assert np.allclose(track.lo[k], lo) and np.allclose(track.hi[k], hi)
            assert np.allclose(track.at(k).center, c.center)
    crate = tracks.tracks[1]
    assert crate.volume == pytest.approx(0.5 * 0.4 * 0.3) and crate.min_y[0] == pytest.approx(0.0)
    assert tracks.of_body("ball") == [tracks.tracks[0]]


def test_a_part_without_telemetry_is_skipped_and_an_unsized_track_has_only_a_centre(evidence):
    ghost = part(part_id="ghost", actor_id="nobody", body_id="nobody", size=(1, 1, 1))
    mesh = part("MeshCollider", part_id="ball", actor_id="ball", body_id="ball")
    tracks = collider_tracks([ghost, mesh], evidence.telemetry)
    assert [s.part_id for s in tracks.skipped] == ["ghost"]
    [wheel] = tracks.tracks
    assert wheel.shape == UNSIZED and not wheel.sized and np.array_equal(wheel.lo, wheel.hi)
    assert np.allclose(wheel.lo, wheel.center) and np.allclose(wheel.tilt_deg(), 0.0)


def test_tilt_of_a_track_is_the_angle_of_its_most_upward_face(evidence):
    crate = collider_tracks([evidence.manifest.body("crate").parts[0]], evidence.telemetry).tracks[0]
    assert np.allclose(crate.tilt_deg(), 0.0)  # turned about the vertical only
    pipe = collider_tracks([evidence.manifest.body("pipe").parts[0]], evidence.telemetry).tracks[0]
    assert np.allclose(pipe.tilt_deg(), 0.0)  # lying along x
    from eval_v4.geometry import ColliderTrack
    tilted = ColliderTrack(crate.part, BOX, crate.center[:1], np.array([quat_to_matrix((np.sin(np.radians(10)), 0, 0, np.cos(np.radians(10))))]),
                           crate.lo[:1], crate.hi[:1], 1.0)
    assert tilted.tilt_deg()[0] == pytest.approx(20.0)  # the quaternion above turns 20 degrees


def test_centre_of_mass_is_the_volume_weighted_mean_of_the_collider_centres():
    small = box_collider([0, 0, 0], [0.5, 0.5, 0.5])  # volume 1
    big = box_collider([4, 0, 0], [1.0, 1.0, 1.0])  # volume 8
    assert np.allclose(center_of_mass([small, big]), [32 / 9, 0, 0])
    assert np.allclose(center_of_mass([small]), [0, 0, 0])
    a, b = sphere_collider([0, 0, 0], 1.0), capsule_collider([2, 0, 0], 0.5, 3.0)
    assert collider_volume(a) == pytest.approx(4 / 3 * math.pi) and collider_volume(b) == pytest.approx(math.pi * 0.25 * 2.0 + 4 / 3 * math.pi * 0.125)
    unsized = part_collider(part("MeshCollider"), (1, 2, 3), (0, 0, 0, 1))
    assert collider_volume(unsized) == 0.0 and np.allclose(center_of_mass([unsized]), [1, 2, 3])


def test_track_centre_of_mass_follows_the_volumes(evidence):
    crate, ball = (collider_tracks([evidence.manifest.body(b).parts[0]], evidence.telemetry).tracks[0] for b in ("crate", "ball"))
    com = track_center_of_mass([crate, ball])
    w = crate.volume / (crate.volume + ball.volume)
    assert np.allclose(com[0], w * crate.center[0] + (1 - w) * ball.center[0])
    assert np.allclose(track_center_of_mass([crate]), crate.center)


# ---- separation ----------------------------------------------------------------------------------------

def test_separation_of_boxes_by_face_edge_and_corner():
    a = box_collider([0, 0, 0], [0.5, 0.5, 0.5])
    assert separation(a, box_collider([2, 0, 0], [0.5, 0.5, 0.5])) == pytest.approx(1.0)  # face to face
    assert separation(a, box_collider([1.5, 1.5, 0], [0.5, 0.5, 0.5])) == pytest.approx(math.sqrt(0.5))  # edge to edge
    assert separation(a, box_collider([2, 2, 2], [0.5, 0.5, 0.5])) == pytest.approx(math.sqrt(3))  # corner to corner
    assert separation(a, box_collider([2, 0, 0], [0.5, 0.5, 0.5], yaw_matrix(45))) == pytest.approx(2 - 0.5 - 0.5 * S2)


def test_separation_is_zero_when_touching_or_overlapping_and_symmetric():
    a = box_collider([0, 0, 0], [0.5, 0.5, 0.5])
    assert separation(a, box_collider([1, 0, 0], [0.5, 0.5, 0.5])) == 0.0
    assert separation(a, box_collider([0.5, 0, 0], [0.5, 0.5, 0.5])) == 0.0
    b = box_collider([3, 0.3, -1], [0.2, 0.1, 0.4], yaw_matrix(20))
    assert separation(a, b) == pytest.approx(separation(b, a))


def test_separation_of_boxes_with_spheres_and_capsules():
    a = box_collider([0, 0, 0], [0.5, 0.5, 0.5])
    assert separation(a, sphere_collider([3, 0, 0], 0.25)) == pytest.approx(2.25)
    assert separation(a, sphere_collider([1.5, 1.5, 0], 0.25)) == pytest.approx(math.sqrt(2) - 0.25)  # off an edge
    assert separation(a, capsule_collider([0, 2, 0], 0.1, 1.0, axis=0)) == pytest.approx(1.4)  # lying above
    assert separation(a, capsule_collider([3, 0, 0], 0.1, 2.0, axis=0)) == pytest.approx(1.5)  # core from x 2.1
    assert separation(sphere_collider([0, 0, 0], 1.0), sphere_collider([5, 0, 0], 0.5)) == pytest.approx(3.5)
    assert separation(capsule_collider([0, 0, 0], 0.1, 2.0, axis=0), capsule_collider([0, 1, 0], 0.1, 2.0, axis=2)) == pytest.approx(0.8)
    assert separation(sphere_collider([0, 0, 0], 1.0), sphere_collider([1.5, 0, 0], 0.5)) == 0.0


def test_separation_of_a_capsule_endpoint_to_a_box_face():
    a = box_collider([0, 0, 0], [0.5, 0.5, 0.5])
    cap = capsule_collider([2.0, 0, 0], 0.1, 1.2, axis=0)  # core from x 1.5 to 2.5
    assert separation(a, cap) == pytest.approx(1.0 - 0.1)


def test_separation_of_an_unsized_collider_is_unknown():
    unsized = part_collider(part("MeshCollider"), (0, 0, 0), (0, 0, 0, 1))
    assert separation(unsized, box_collider([2, 0, 0], [0.5, 0.5, 0.5])) is None


# ---- footprints against a polygon ----------------------------------------------------------------------

def test_a_footprint_within_a_convex_polygon():
    assert footprint_within_polygon(box_collider([2, 1, 2], [0.5, 0.1, 0.5]), SQUARE)
    assert not footprint_within_polygon(box_collider([3.8, 1, 2], [0.5, 0.1, 0.5]), SQUARE)  # sticks out by 0.3
    assert footprint_within_polygon(box_collider([3.8, 1, 2], [0.5, 0.1, 0.5]), SQUARE, tol=0.31)
    assert footprint_within_polygon(sphere_collider([2, 1, 2], 1.9), SQUARE)
    assert not footprint_within_polygon(sphere_collider([2, 1, 2], 2.1), SQUARE)  # the radius counts
    assert footprint_within_polygon(capsule_collider([2, 1, 2], 0.2, 3.0, axis=0), SQUARE)
    assert not footprint_within_polygon(capsule_collider([2, 1, 2], 0.2, 4.2, axis=0), SQUARE)


def test_a_footprint_overlapping_a_convex_polygon():
    assert footprint_overlaps_polygon(box_collider([3.8, 1, 2], [0.5, 0.1, 0.5]), SQUARE)
    assert not footprint_overlaps_polygon(box_collider([5, 1, 2], [0.5, 0.1, 0.5]), SQUARE)
    assert not footprint_overlaps_polygon(box_collider([4.5, 1, 2], [0.5, 0.1, 0.5]), SQUARE)  # touching an edge only
    assert footprint_overlaps_polygon(sphere_collider([4.2, 1, 2], 0.5), SQUARE)


# ---- bridge decks ----------------------------------------------------------------------------------------

def test_bridge_decks_of_the_build(evidence):
    [deck] = bridge_decks(evidence.manifest, evidence.telemetry, 2)
    assert deck.body_id == "hazard_1" and deck.hazard_id == "bridge:hazard_1"
    assert deck.width_m is None and deck.slope_deg == pytest.approx(0.0)
    assert sorted(map(tuple, deck.polygon.tolist())) == sorted([(-1.3, 21.0), (1.3, 21.0), (1.3, 27.0), (-1.3, 27.0)])
    assert deck.top_at(0.0, 24.0) == pytest.approx(0.0) and deck.collider.shape == BOX


def test_a_validity_limit_that_is_asked_for_needs_a_known_value(evidence):
    assert bridge_decks(evidence.manifest, evidence.telemetry, 2, min_width_m=1.0) == []  # width not recorded
    assert len(bridge_decks(evidence.manifest, evidence.telemetry, 2, max_slope_deg=15.0)) == 1
    assert bridge_decks(evidence.manifest, evidence.telemetry, 2, max_slope_deg=-1.0) == []


def test_a_deck_with_a_recorded_width_and_slope_is_filtered_by_the_limits(evidence):
    import copy
    manifest = copy.copy(evidence.manifest)
    as_built = copy.deepcopy(dict(evidence.manifest.as_built))
    as_built["hazards"][1].update(width_m=0.8, slope_deg=20.0)
    object.__setattr__(manifest, "as_built", as_built)
    [deck] = bridge_decks(manifest, evidence.telemetry, 2)
    assert deck.width_m == 0.8 and deck.slope_deg == 20.0
    assert bridge_decks(manifest, evidence.telemetry, 2, min_width_m=1.0) == []
    assert bridge_decks(manifest, evidence.telemetry, 2, max_slope_deg=15.0) == []
    assert len(bridge_decks(manifest, evidence.telemetry, 2, min_width_m=0.8, max_slope_deg=20.0)) == 1


def test_a_deck_the_builder_gave_no_collider_is_not_usable(evidence):
    import copy
    manifest = copy.copy(evidence.manifest)
    as_built = copy.deepcopy(dict(evidence.manifest.as_built))
    as_built["hazards"][1]["deck_has_collider"] = False
    object.__setattr__(manifest, "as_built", as_built)
    assert bridge_decks(manifest, evidence.telemetry, 2) == []
    as_built["hazards"][1]["deck_has_collider"] = True
    assert len(bridge_decks(manifest, evidence.telemetry, 2)) == 1


def test_a_point_or_collider_on_a_deck(evidence):
    decks = bridge_decks(evidence.manifest, evidence.telemetry, 2)
    margin = 0.02
    assert on_deck(decks, (0.0, 0.5, 24.0), margin=margin) is decks[0]
    assert on_deck(decks, (0.0, -0.019, 24.0), margin=margin) is decks[0]  # sunk into the deck by less than the margin
    assert on_deck(decks, (0.0, -0.021, 24.0), margin=margin) is None  # under it
    assert on_deck(decks, (1.31, 0.5, 24.0), margin=margin) is None  # beside it
    assert on_deck(decks, (1.31, 0.5, 24.0), margin=margin, tol=0.02) is decks[0]
    foot = box_collider([0.0, 0.0375, 24.0], [0.1, 0.0375, 0.14])
    assert on_deck(decks, foot, margin=margin) is decks[0]
    straddling = box_collider([1.25, 0.0375, 24.0], [0.1, 0.0375, 0.14])  # 0.05 beyond the edge
    assert on_deck(decks, straddling, margin=margin) is None
    assert on_deck(decks, straddling, margin=margin, tol=0.06) is decks[0]
    assert on_deck(decks, part_collider(part("MeshCollider"), (0, 0, 24), (0, 0, 0, 1)), margin=margin) is None
    assert on_deck([], (0.0, 0.5, 24.0), margin=margin) is None
    with pytest.raises(ValueError):
        on_deck(decks, (0.0, 0.5, 24.0), margin=-0.01)
