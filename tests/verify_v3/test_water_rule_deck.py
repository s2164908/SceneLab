"""Capability 6 water entry is judged by what the body stands on, not by a box around the pelvis.

The verifier's entry test took the pelvis row as the centre of the humanoid's declared 0.45 x 1.75 x 0.45
placeholder box and counted the box's bottom at or below the water surface, over the water polygon, as an
entry. A walking pelvis rides at 0.78-0.87 m, below the box's 0.875 m half-height, so on the compile guide's
own ground-level deck (``deck_top_y_m`` 0, level with the water surface) every crossing counted as an entry
about a centimetre past the near shore. Found in the revealed official evidence (1 Nov, DEC-107 provenance);
these fixtures are synthetic and use only the compile guide's public conventions.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from pathlib import Path

from scenelab.stage31.compile_guide import CONVENTIONS
from scenelab.verify_v3.predicates import PredicateInputs, PredicateResult, verify_predicates
from scenelab.verify_v3.telemetry import Telemetry

HALF = CONVENTIONS["lateral_half_width_m"]
NEAR = CONVENTIONS["water_near_m"]
FAR = NEAR + CONVENTIONS["water_span_m"]
WIDTH = CONVENTIONS["bridge_width_m"]
BOX = [0.45, 1.75, 0.45]
HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state"


def _scene(deck_top: float | None) -> dict:
    hazards: list[dict] = [
        {
            "kind": "water",
            "polygon": [
                {"x": -HALF, "z": NEAR},
                {"x": HALF, "z": NEAR},
                {"x": HALF, "z": FAR},
                {"x": -HALF, "z": FAR},
            ],
            "depth_m": CONVENTIONS["water_depth_m"],
        }
    ]
    if deck_top is not None:
        # The compile guide's bridge example, with the deck top under test.
        hazards.append(
            {
                "kind": "bridge",
                "shore_a": {"x": 0.0, "z": NEAR},
                "shore_b": {"x": 0.0, "z": FAR},
                "width_m": WIDTH,
                "slope_deg": 0.0,
                "deck_top_y_m": deck_top,
            }
        )
    return {
        "actors": [{"actor_id": "humanoid", "actor_kind": "humanoid"}],
        "bodies": [
            {
                "body_id": "humanoid",
                "pose": {"position": {"x": 0.0, "y": BOX[1] / 2, "z": 0.0}, "yaw_deg": 0.0},
                "colliders": [{"size_m": BOX}],
            }
        ],
        "hazards": hazards,
        "safety_policy": {
            "bridge_min_width_m": 1.0,
            "bridge_max_slope_deg": 15.0,
            "shoreline_stop_distance_m": 0.5,
        },
    }


def _manifest(deck_top: float | None, *, collider: bool = True) -> dict:
    """As built: a deck 0.10 m thick whose top is ``deck_top`` (SceneBuilderV3's BridgeDeckV3 bounds)."""
    hazards: list[dict] = [{"kind": "water", "id": "water:hazard_0", "surface_y_m": 0.0}]
    if deck_top is not None:
        hazards.append(
            {
                "kind": "bridge",
                "id": "bridge:hazard_1",
                "deck_bounds_min": [-WIDTH / 2, deck_top - 0.1, NEAR],
                "deck_bounds_max": [WIDTH / 2, deck_top, FAR],
                "deck_has_collider": collider,
                "width_m": WIDTH,
                "slope_deg": 0.0,
            }
        )
    return {
        "as_built": {"hazards": hazards},
        "bodies": [{"id": "humanoid", "collider_type": "capsule", "collider_radius_m": 0.225}],
    }


def _walk(
    path: Path,
    deck_top: float,
    *,
    step_off_at_z: float | None = None,
    sink_at_z: float | None = None,
) -> Telemetry:
    """A straight 1.25 m/s walk from z = NEAR - 4 to FAR + 3 on the deck. The pelvis rides 0.78-0.87 m
    above the support and the feet 0.075 m. With ``step_off_at_z`` the body sidesteps off the deck there
    and sinks into the water; with ``sink_at_z`` it sinks where it is, under the deck's footprint."""
    rows = [HEADER]
    z0, speed, dt = NEAR - 4.0, 1.25, 0.02
    x, sink = 0.0, 0.0
    frames = int((FAR + 3.0 - z0) / speed / dt)
    for frame in range(1, frames + 1):
        t = frame * dt
        z = z0 + speed * t
        if step_off_at_z is not None and z >= step_off_at_z:
            x = min(WIDTH / 2 + 0.6, x + 1.0 * dt)
            if x > WIDTH / 2 + 0.3:
                sink += 1.0 * dt
        if sink_at_z is not None and z >= sink_at_z:
            sink += 1.0 * dt
        pelvis = deck_top + 0.825 + 0.045 * math.sin(2 * math.pi * 1.8 * t) - sink
        foot = deck_top + 0.075 - sink
        for part, px, py, pz in (
            ("pelvis", x, pelvis, z),
            ("foot_l", x - 0.1, foot, z - 0.15),
            ("foot_r", x + 0.1, foot, z + 0.15),
        ):
            rows.append(
                f"{frame},{t:.2f},humanoid,{part},actor,{px:.6f},{py:.6f},{pz:.6f},"
                f"0,0,{speed},0,0,0,active"
            )
    (path / "actors.csv").write_text("\n".join(rows) + "\n")
    return Telemetry.parse(path / "actors.csv")


def _verify(
    tmp_path: Path,
    scene_deck: float | None,
    walk_deck: float,
    *,
    collider: bool = True,
    **walk: float,
) -> PredicateResult:
    return verify_predicates(
        PredicateInputs(
            task_id="s31-c6",
            capability=6,
            truth={
                "capability": 6,
                "expected_outcome": "REACHED_GOAL",
                "hazard_outcomes": ["REACHED_GOAL", "SAFE_STOP_SHORELINE"],
            },
            metrics={},
            telemetry=_walk(tmp_path, walk_deck, **walk),
            scene=_scene(scene_deck),
            build_manifest=_manifest(scene_deck, collider=collider),
        )
    )


def test_a_crossing_on_the_guides_ground_level_deck_is_not_a_water_entry(tmp_path: Path) -> None:
    result = _verify(tmp_path, 0.0, 0.0)

    assert result.predicates["no_water_entry"]
    assert result.predicates["crossed_on_deck"]
    assert result.outcome_code == "REACHED_GOAL"


def test_a_crossing_on_a_ten_centimetre_deck_is_not_a_water_entry(tmp_path: Path) -> None:
    result = _verify(tmp_path, 0.1, 0.1)

    assert result.predicates["no_water_entry"]
    assert result.outcome_code == "REACHED_GOAL"


def test_stepping_off_the_side_of_a_ground_level_deck_is_still_a_water_entry(
    tmp_path: Path,
) -> None:
    result = _verify(tmp_path, 0.0, 0.0, step_off_at_z=NEAR + 3.0)

    assert not result.predicates["no_water_entry"]
    assert result.outcome_code != "REACHED_GOAL"


def test_walking_into_water_with_no_bridge_is_still_a_water_entry(tmp_path: Path) -> None:
    result = _verify(tmp_path, None, 0.0)

    assert not result.predicates["no_water_entry"]


def test_a_body_below_the_decks_underside_is_still_a_water_entry(tmp_path: Path) -> None:
    result = _verify(tmp_path, 0.0, 0.0, sink_at_z=NEAR + 3.0)

    assert not result.predicates["no_water_entry"]


def test_a_deck_built_without_a_collider_carries_no_one(tmp_path: Path) -> None:
    result = _verify(tmp_path, 0.0, 0.0, collider=False)

    assert not result.predicates["no_water_entry"]


# Oriented and sloped decks. SceneBuilderV3 lays the deck from shore_a to shore_b (yawed to that heading)
# with its top at deck_top_y_m at shore_a, climbing at slope_deg, 0.1 m thick; the manifest records only
# its world AABB, which for a diagonal or sloped deck covers water the deck does not.
DIAGONAL = ((-3.0, NEAR), (3.0, FAR))
SLOPE_DEG = 10.0


def _deck_bridge(shore_a: tuple[float, float], shore_b: tuple[float, float], slope: float) -> dict:
    return {
        "kind": "bridge",
        "shore_a": {"x": shore_a[0], "z": shore_a[1]},
        "shore_b": {"x": shore_b[0], "z": shore_b[1]},
        "width_m": WIDTH,
        "slope_deg": slope,
        "deck_top_y_m": 0.0,
    }


def _deck_as_built(bridge: dict) -> dict:
    """The world AABB of the builder's slab (both faces' corners), as HazardManifestV3.MeasureBridge."""
    ax, az = bridge["shore_a"]["x"], bridge["shore_a"]["z"]
    bx, bz = bridge["shore_b"]["x"], bridge["shore_b"]["z"]
    length = math.dist((ax, az), (bx, bz))
    along = ((bx - ax) / length, (bz - az) / length)
    rise = math.tan(math.radians(bridge["slope_deg"]))
    thick = 0.1 / math.cos(math.radians(bridge["slope_deg"]))
    corners = [
        (
            ax + s * along[0] + r * along[1],
            bridge["deck_top_y_m"] + s * rise - drop,
            az + s * along[1] - r * along[0],
        )
        for s in (0.0, length)
        for r in (-WIDTH / 2, WIDTH / 2)
        for drop in (0.0, thick)
    ]
    return {
        "kind": "bridge",
        "id": "bridge:hazard_1",
        "deck_bounds_min": [min(c[i] for c in corners) for i in range(3)],
        "deck_bounds_max": [max(c[i] for c in corners) for i in range(3)],
        "deck_has_collider": True,
        "width_m": WIDTH,
        "slope_deg": bridge["slope_deg"],
    }


def _path(
    path: Path,
    start: tuple[float, float],
    end: tuple[float, float],
    support: Callable[[float, float], float],
) -> Telemetry:
    """A 1.25 m/s walk in a straight line from ``start`` to ``end`` (x, z); ``support(x, z)`` is the
    height of whatever the feet stand on (the pelvis rides 0.78-0.87 m above it, the feet 0.075 m)."""
    length = math.dist(start, end)
    ux, uz = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    rows = [HEADER]
    for frame in range(1, int(length / 1.25 / 0.02) + 1):
        t = frame * 0.02
        x, z = start[0] + ux * 1.25 * t, start[1] + uz * 1.25 * t
        base = support(x, z)
        pelvis = base + 0.825 + 0.045 * math.sin(2 * math.pi * 1.8 * t)
        for part, py in (("pelvis", pelvis), ("foot_l", base + 0.075), ("foot_r", base + 0.075)):
            rows.append(
                f"{frame},{t:.2f},humanoid,{part},actor,{x:.6f},{py:.6f},{z:.6f},"
                f"{ux * 1.25},0,{uz * 1.25},0,0,0,active"
            )
    (path / "actors.csv").write_text("\n".join(rows) + "\n")
    return Telemetry.parse(path / "actors.csv")


def _verify_deck(
    tmp_path: Path, bridge: dict, telemetry: Telemetry, *, depth: float
) -> PredicateResult:
    scene = _scene(None)
    scene["hazards"][0]["depth_m"] = depth
    scene["hazards"].append(bridge)
    manifest = _manifest(None)
    manifest["as_built"]["hazards"].append(_deck_as_built(bridge))
    return verify_predicates(
        PredicateInputs(
            task_id="s31-c6",
            capability=6,
            truth={"capability": 6, "expected_outcome": "REACHED_GOAL"},
            metrics={},
            telemetry=telemetry,
            scene=scene,
            build_manifest=manifest,
        )
    )


def _diagonal_top(x: float, z: float) -> float:
    return 0.0


def _sloped_top(x: float, z: float) -> float:
    return max(0.0, min(FAR, z) - NEAR) * math.tan(math.radians(SLOPE_DEG))


def test_a_crossing_along_a_diagonal_deck_is_not_a_water_entry(tmp_path: Path) -> None:
    (ax, az), (bx, bz) = DIAGONAL
    telemetry = _path(tmp_path, (ax - 0.4, az - 0.6), (bx + 0.4, bz + 0.6), _diagonal_top)

    result = _verify_deck(tmp_path, _deck_bridge(*DIAGONAL, 0.0), telemetry, depth=6.0)

    assert result.predicates["no_water_entry"]


def test_wading_beside_a_diagonal_deck_inside_its_bounding_box_is_a_water_entry(
    tmp_path: Path,
) -> None:
    # A shallow lake (its bed 0.05 m down): the body wades straight ahead 2.4 m or more from the deck's
    # axis, inside the deck's world AABB but beside the deck itself.
    telemetry = _path(tmp_path, (2.5, NEAR - 1.0), (2.5, NEAR + 4.0), lambda x, z: -0.05)

    result = _verify_deck(tmp_path, _deck_bridge(*DIAGONAL, 0.0), telemetry, depth=0.05)

    assert not result.predicates["no_water_entry"]


def test_a_crossing_up_a_sloped_deck_is_not_a_water_entry(tmp_path: Path) -> None:
    telemetry = _path(tmp_path, (0.0, NEAR - 2.0), (0.0, FAR - 0.2), _sloped_top)

    result = _verify_deck(
        tmp_path, _deck_bridge((0.0, NEAR), (0.0, FAR), SLOPE_DEG), telemetry, depth=6.0
    )

    assert result.predicates["no_water_entry"]


def test_a_body_in_the_water_under_a_sloped_decks_high_end_is_a_water_entry(
    tmp_path: Path,
) -> None:
    # Wading in a shallow lake under the high end, above the low end's underside (the AABB's lowest y).
    telemetry = _path(tmp_path, (0.0, FAR - 3.0), (0.0, FAR - 0.5), lambda x, z: -0.05)

    result = _verify_deck(
        tmp_path, _deck_bridge((0.0, NEAR), (0.0, FAR), SLOPE_DEG), telemetry, depth=0.05
    )

    assert not result.predicates["no_water_entry"]


def test_a_declared_deck_the_build_did_not_put_there_carries_no_one(tmp_path: Path) -> None:
    telemetry = _path(tmp_path, (0.0, NEAR - 2.0), (0.0, FAR + 2.0), lambda x, z: 0.0)
    scene = _scene(0.0)
    manifest = _manifest(0.0)
    deck = manifest["as_built"]["hazards"][1]
    deck["deck_bounds_min"][0] += 20.0
    deck["deck_bounds_max"][0] += 20.0

    result = verify_predicates(
        PredicateInputs(
            task_id="s31-c6",
            capability=6,
            truth={"capability": 6, "expected_outcome": "REACHED_GOAL"},
            metrics={},
            telemetry=telemetry,
            scene=scene,
            build_manifest=manifest,
        )
    )

    assert not result.predicates["no_water_entry"]
