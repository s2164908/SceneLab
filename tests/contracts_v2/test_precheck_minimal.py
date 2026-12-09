"""S3-B08 acceptance: the shared pre-check is exactly the minimal t = 0 check of 03 §7.6
(``test_precheck_minimal``).

It must catch box overlap above 0.01 m, out-of-bounds, support and straight route-corridor
clearance, and must *not* catch anything that needs a turn sweep, a mover schedule, a lighting lint
or physics: those are what make the LINT and EMERGENT defect classes pre-check-invisible
(05 §9.1).  The defect cases below use the 05 §9.2 library's injection pointers on the canonical
scenes.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import Obb2, obb_overlap_depth, segment_hits_obb
from scenelab.contracts.v2.precheck import CORRIDOR_MARGIN_M, precheck_errors, wall_pieces
from scenelab.contracts.v2.scene import RoomShellSpec, SceneSpec


def edit(spec: SceneSpec, change: Any) -> SceneSpec:
    doc = copy.deepcopy(spec.model_dump(mode="json"))
    change(doc)
    return SceneSpec.model_validate(doc)


def codes(spec: SceneSpec, cat: Catalogue) -> list[tuple[str, str]]:
    return [(e.code, e.pointer) for e in precheck_errors(spec, cat)]


def test_canonical_scenes_pass(
    apt: SceneSpec, apt_cat: Catalogue, yard: SceneSpec, yard_cat: Catalogue
) -> None:
    assert precheck_errors(apt, apt_cat) == []
    assert precheck_errors(yard, yard_cat) == []


# --- what it catches ---------------------------------------------------------------------------
def test_overlap_above_one_centimetre_fails(apt: SceneSpec, apt_cat: Catalogue) -> None:
    # The chair's box ends at z = 2.775 and the table's starts at 2.8: 0.025 m apart.
    def push(d: float) -> Callable[[dict[str, Any]], None]:
        return lambda doc: doc["objects"]["chair_01"]["transform"]["position"].update(z=2.55 + d)

    assert codes(edit(apt, push(0.034)), apt_cat) == []  # 0.009 m overlap: within tolerance
    found = codes(edit(apt, push(0.040)), apt_cat)  # 0.015 m overlap
    assert ("overlap", "/objects/chair_01") in found


def test_spawn_interpenetration_fails(apt: SceneSpec, apt_cat: Catalogue) -> None:
    """CAL3: the robot spawned inside the cleaning cart."""
    spec = edit(apt, lambda d: d["robots"]["jackal_0"]["spawn"]["position"].update(x=2.2, z=0.9))
    assert any(code == "overlap" for code, _ in codes(spec, apt_cat))


def test_out_of_bounds_fails(
    apt: SceneSpec, apt_cat: Catalogue, yard: SceneSpec, yard_cat: Catalogue
) -> None:
    spec = edit(apt, lambda d: d["objects"]["table_01"]["transform"]["position"].update(x=6.8))
    assert ("out_of_bounds", "/objects/table_01") in codes(spec, apt_cat)
    spec = edit(apt, lambda d: d["robots"]["jackal_0"]["goal"].update(x=7.5))
    assert ("out_of_bounds", "/robots/jackal_0/goal") in codes(spec, apt_cat)
    spec = edit(yard, lambda d: d["objects"]["car_01"]["transform"]["position"].update(x=7.5))
    assert ("out_of_bounds", "/objects/car_01") in codes(spec, yard_cat)


def test_support_fails(apt: SceneSpec, apt_cat: Catalogue) -> None:
    # CAL2: a 5 cm floating prop.
    spec = edit(apt, lambda d: d["objects"]["chair_01"]["transform"]["position"].update(y=0.05))
    assert ("support", "/objects/chair_01") in codes(spec, apt_cat)
    # The mug lifted off the table, and moved beyond its edge.
    spec = edit(apt, lambda d: d["objects"]["mug_01"]["transform"]["position"].update(y=0.80))
    assert ("support", "/objects/mug_01") in codes(spec, apt_cat)
    spec = edit(apt, lambda d: d["objects"]["mug_01"]["transform"]["position"].update(x=6.5))
    assert ("support", "/objects/mug_01") in codes(spec, apt_cat)
    # The wall shelf pulled 0.3 m off its wall.
    spec = edit(apt, lambda d: d["objects"]["shelf_01"]["transform"]["position"].update(x=0.43))
    assert ("support", "/objects/shelf_01") in codes(spec, apt_cat)


def test_straight_corridor_object_fails(apt: SceneSpec, apt_cat: Catalogue) -> None:
    """An obstacle on the straight route (half-width 0.21 + 0.05 m) at t = 0 fails."""
    spec = edit(
        apt, lambda d: d["objects"]["chair_01"]["transform"]["position"].update(x=4.75, z=1.75)
    )
    assert ("corridor", "/objects/chair_01") in codes(spec, apt_cat)


def test_narrow_door_fails_d15(apt: SceneSpec, apt_cat: Catalogue) -> None:
    """D15 (VIS-0): a 0.40 m door on the route, narrower than the Jackal; 1.0 m is the control."""
    spec = edit(apt, lambda d: d["shell"]["openings"]["door_kitchen"].update(width_m=0.40))
    assert ("corridor", "/robots/jackal_0/waypoints") in codes(spec, apt_cat)
    # 0.52 m is exactly the corridor width (2 x 0.26): a wall end touching it is not a crossing.
    spec = edit(apt, lambda d: d["shell"]["openings"]["door_kitchen"].update(width_m=0.6))
    assert codes(spec, apt_cat) == []


def test_window_does_not_open_the_wall(apt: SceneSpec, apt_cat: Catalogue) -> None:
    pieces = wall_pieces(apt.shell)  # type: ignore[arg-type]
    # The west wall (x = 0) keeps its full length: the window has a sill.
    west = sum(abs(b[1] - a[1]) for a, b in pieces if a[0] == b[0] == 0.0)
    assert math.isclose(west, 4.0 + 2.0)  # hall 4 m + store 2 m
    # The kitchen door is cut out of both the hall's and the kitchen's coincident walls.
    at_x3 = sum(
        abs(b[1] - a[1]) for a, b in pieces if a[0] == b[0] == 3.0 and max(a[1], b[1]) <= 4.0
    )
    assert math.isclose(
        at_x3, 2 * (4.0 - 1.2)
    )  # each 4 m wall less the 1.2 m door (DEC-49; 1.0 m before)


def test_motif_members_are_checked(apt: SceneSpec, apt_cat: Catalogue) -> None:
    """Members are expanded before the check: moving the kitchen units to the kitchen's west wall
    (edge 3, x = 3) puts them across the doorway and the robot's corridor; findings about members
    point at the motif's params."""
    spec = edit(apt, lambda d: d["motifs"]["kitchen_units"]["params"].update(edge=3))
    found = codes(spec, apt_cat)
    assert ("corridor", "/motifs/kitchen_units/params") in found


# --- what it deliberately does not catch (pre-check-invisible) ------------------------------------
INVISIBLE = {
    # LINT-spec D3: the sun parented to the robot (light pose lint).
    "D3": lambda d: d["lighting"]["sun"].update(attach_to="jackal_0"),
    # LINT-geom D2: URP shadow distance 8 m (camera-distance lint).
    "D2": lambda d: d["lighting"]["urp"].update(shadow_distance_m=8.0),
    # LINT-spec D16: a crossing cart with its shadow off.
    "D16": lambda d: d["objects"]["cart_01"]["render"].update(cast_shadows="off"),
    # LINT-geom D6: the cart parks on the route at t = 10 s with carving off (a schedule lint).
    "D6": lambda d: d["objects"]["cart_01"]["motion"]["keyframes"][1].update(
        position={"x": 4.6, "y": 0.0, "z": 1.7}
    ),
    # LINT-geom D11: the cart excluded from the bake (nav role) - roles are not linted.
    "D11-role": lambda d: d["objects"]["chair_01"]["nav"].update(role="ignored"),
    # EMERGENT D12b: a 0.12 m threshold on the route.
    "D12b": lambda d: d["shell"]["features"]["thr_kitchen"].update(height_m=0.12),
    # EMERGENT D10a and D10b: payload CoM 0.6 m; wheel friction 0.1.
    "D10a": lambda d: d["robots"]["jackal_0"]["payload"].update(com_height_m=0.6),
    "D10b": lambda d: d["robots"]["jackal_0"]["params"].update(wheel_friction=0.1),
}


@pytest.mark.parametrize("defect", sorted(INVISIBLE))
def test_precheck_minimal_does_not_lint(defect: str, apt: SceneSpec, apt_cat: Catalogue) -> None:
    assert codes(edit(apt, INVISIBLE[defect]), apt_cat) == []


def test_no_turn_sweep_d11(apt: SceneSpec, apt_cat: Catalogue) -> None:
    """D11's geometry: an object 0.30 m from a turn vertex lies outside the 0.26 m straight corridor
    but inside the Jackal's 0.334 m turn sweep; the pre-check must pass it (LINT-geom)."""
    half = apt_cat.robot_prefabs["jackal_ab_v1"].half_width_m + CORRIDOR_MARGIN_M
    assert math.isclose(half, 0.26)

    # The route turns at waypoint (3.5, 2.0) from +x towards (6.0, 1.5).  A planter whose nearest
    # face is 0.30 m from that vertex, on the outside of the turn, clears both straight corridors.
    def put(doc: dict[str, Any]) -> None:
        doc["objects"]["planter_01"] = {
            "asset_id": "planter",
            "zone_id": "z_kitchen",
            "transform": {
                "position": {"x": 3.5, "y": 0.0, "z": 2.55},
                "yaw_deg": 0.0,
                "uniform_scale": 1.0,
            },
            "support": {"kind": "floor", "ref_id": None},
            "physics": {"role": "static", "mass_kg": 20.0, "material": "ceramic_v1"},
            "render": {
                "cast_shadows": "on",
                "receive_shadows": True,
                "material_variant": "terracotta",
            },
            "nav": {"role": "ignored"},
            "motion": {"kind": "none", "keyframes": []},
        }

    spec = edit(apt, put)
    # Its box spans z 2.30 to 2.80: 0.30 m from the vertex at z = 2.0, beyond the 0.26 m corridor.
    assert codes(spec, apt_cat) == []


# --- geometry properties -----------------------------------------------------------------------
coords = st.floats(min_value=-20, max_value=20, allow_nan=False)
halves = st.floats(min_value=0.05, max_value=3, allow_nan=False)
yaws = st.floats(min_value=-360, max_value=360, allow_nan=False)


@settings(max_examples=200, deadline=None)
@given(
    a=st.tuples(coords, coords, halves, halves, yaws),
    b=st.tuples(coords, coords, halves, halves, yaws),
    shift=st.tuples(coords, coords),
    turn=yaws,
)
def test_property_overlap_is_symmetric_and_rigid(
    a: tuple[float, ...], b: tuple[float, ...], shift: tuple[float, float], turn: float
) -> None:
    A, B = Obb2(*a), Obb2(*b)
    d = obb_overlap_depth(A, B)
    assert math.isclose(d, obb_overlap_depth(B, A), abs_tol=1e-9)

    def move(box: Obb2) -> Obb2:
        r = math.radians(turn)
        # Rotate the centre about the origin by ``turn`` with the same convention as the yaw.
        x = box.cx * math.cos(r) + box.cz * math.sin(r) + shift[0]
        z = -box.cx * math.sin(r) + box.cz * math.cos(r) + shift[1]
        return Obb2(x, z, box.hx, box.hz, box.yaw_deg + turn)

    assert math.isclose(d, obb_overlap_depth(move(A), move(B)), abs_tol=1e-6)


@settings(max_examples=200, deadline=None)
@given(box=st.tuples(coords, coords, halves, halves, yaws))
def test_property_a_box_overlaps_itself_by_its_smallest_extent(box: tuple[float, ...]) -> None:
    b = Obb2(*box)
    assert math.isclose(obb_overlap_depth(b, b), 2 * min(b.hx, b.hz), rel_tol=1e-6, abs_tol=1e-9)
    corners = b.corners()
    # A diagonal through the box is a hit; a segment along an edge only touches it.
    assert segment_hits_obb(corners[0], corners[2], b)
    assert not segment_hits_obb(corners[0], corners[1], b)


def test_room_shell_is_typed(apt: SceneSpec) -> None:
    assert isinstance(apt.shell, RoomShellSpec)
