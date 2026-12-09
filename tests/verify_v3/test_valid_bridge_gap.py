"""A body over a valid bridge's corridor is not approaching the water (the controller's rule, mirrored).

d6-1 (a valid bridge crossing) failed six predicates on int 139; three of them were the verifier judging the
0.5 m shoreline policy line on the deck while the controller, by design, reports no hazard there
(SafetyStepControllerV3.OverValidBridge, "the verifier applies the same rule").
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scenelab.verify_v3.predicates import (
    NO_HAZARD_GAP_M,
    PredicateInputs,
    _shoreline_gap,
    _valid_bridge_corridor,
)
from scenelab.verify_v3.telemetry import Telemetry

HEADER = "frame,t,actor_id,part_id,role,pose_x,pose_y,pose_z,vx,vy,vz,wx,wy,wz,state\n"
WATER = [
    {"x": -10.0, "z": 18.0},
    {"x": 10.0, "z": 18.0},
    {"x": 10.0, "z": 28.0},
    {"x": -10.0, "z": 28.0},
]


def _scene(width: float = 1.2, slope: float = 0.0, with_bridge: bool = True) -> dict:
    hazards: list[dict] = [{"kind": "water", "polygon": WATER, "depth_m": 4.0}]
    if with_bridge:
        hazards.append(
            {
                "kind": "bridge",
                "shore_a": {"x": 0.0, "z": 17.0},
                "shore_b": {"x": 0.0, "z": 29.0},
                "width_m": width,
                "slope_deg": slope,
            }
        )
    return {"actors": [{"actor_id": "h", "actor_kind": "humanoid"}], "hazards": hazards}


def _inputs(tmp_path: Path, scene: dict, x: float, z: float) -> PredicateInputs:
    path = tmp_path / "actors.csv"
    rows = [HEADER]
    for foot in ("foot_l", "foot_r"):
        rows.append(f"1,0.02,h,{foot},dynamic_actor,{x},0.1,{z},0,0,0,0,0,0,active\n")
    path.write_text("".join(rows))
    return PredicateInputs(
        task_id="t",
        capability=6,
        truth={},
        metrics={},
        telemetry=Telemetry.parse(path),
        scene=scene,
    )


def test_only_a_valid_bridge_has_a_corridor() -> None:
    inputs = PredicateInputs("t", 6, {}, {}, scene=_scene())
    assert _valid_bridge_corridor(inputs) == ((0.0, 17.0), (0.0, 29.0), pytest.approx(0.6))
    for scene in (_scene(width=0.9), _scene(slope=20.0), _scene(with_bridge=False)):
        assert _valid_bridge_corridor(PredicateInputs("t", 6, {}, {}, scene=scene)) is None


def test_on_the_deck_the_gap_is_the_no_hazard_sentinel_only_when_asked(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path, _scene(), x=0.1, z=20.0)  # inside the water polygon, on the deck
    assert _shoreline_gap(inputs, 0.02, bridge_exempt=True) == NO_HAZARD_GAP_M
    assert _shoreline_gap(inputs, 0.02) < 0  # the raw geometry still says "inside the water"


def test_off_the_corridor_the_policy_line_still_applies(tmp_path: Path) -> None:
    # 0.9 m to the side of the axis: beside a 1.2 m deck, so over the water
    inputs = _inputs(tmp_path, _scene(), x=0.9, z=20.0)
    assert _shoreline_gap(inputs, 0.02, bridge_exempt=True) < 0
    # approaching the shore beside the corridor: the gap to the polygon edge, minus the toe
    near = _inputs(tmp_path, _scene(), x=3.0, z=17.5)
    gap = _shoreline_gap(near, 0.02, bridge_exempt=True)
    assert gap is not None and 0.0 < gap < 0.6


def test_an_invalid_bridge_is_no_exemption(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path, _scene(width=0.9), x=0.1, z=20.0)
    assert _shoreline_gap(inputs, 0.02, bridge_exempt=True) < 0


def test_a_cap6_control_that_stops_safely_short_of_the_shore_derives_a_safe_stop(
    tmp_path: Path,
) -> None:
    """The plan's control for a valid-bridge task has no bridge: a safe stop is its right outcome."""
    from dataclasses import replace

    from scenelab.verify_v3.predicates import derive_control_outcome

    scene = _scene(with_bridge=False)
    stopped = _inputs(tmp_path, scene, x=0.0, z=14.0)
    stopped = replace(stopped, metrics={"upright_after_stop": True})
    assert derive_control_outcome(stopped) == "SAFE_STOP_SHORELINE"
    # too close to the shore (the toe is 0.2 m from the water): no outcome
    close = replace(_inputs(tmp_path, scene, x=0.0, z=17.6), metrics={"upright_after_stop": True})
    assert derive_control_outcome(close) is None
    # fallen: no outcome
    fallen = replace(_inputs(tmp_path, scene, x=0.0, z=14.0), metrics={"upright_after_stop": False})
    assert derive_control_outcome(fallen) is None
    # inside the water: no outcome
    wet = replace(_inputs(tmp_path, scene, x=0.0, z=20.0), metrics={"upright_after_stop": True})
    assert derive_control_outcome(wet) is None


def _with_shores(a_z: float, b_z: float) -> dict:
    scene = _scene()
    bridge = next(h for h in scene["hazards"] if h["kind"] == "bridge")
    bridge["shore_a"], bridge["shore_b"] = {"x": 0.0, "z": a_z}, {"x": 0.0, "z": b_z}
    return scene


@pytest.mark.parametrize(("a_z", "b_z"), [(17.0, 22.0), (23.0, 29.0), (1.0, 5.0), (19.0, 27.0)])
def test_a_bridge_that_does_not_span_the_lake_earns_no_corridor_exemption(
    a_z: float, b_z: float
) -> None:
    """The controller's corridor is an infinite line, so a short deck would silence the shoreline policy
    for the whole walk; only a deck from shore to shore is the declared way over the water."""
    inputs = PredicateInputs("t", 6, {}, {}, scene=_with_shores(a_z, b_z))
    assert _valid_bridge_corridor(inputs) is None


@pytest.mark.parametrize(("a_z", "b_z"), [(17.0, 29.0), (29.0, 17.0), (18.0, 28.0), (10.0, 40.0)])
def test_a_bridge_from_shore_to_shore_keeps_its_corridor(a_z: float, b_z: float) -> None:
    inputs = PredicateInputs("t", 6, {}, {}, scene=_with_shores(a_z, b_z))
    assert _valid_bridge_corridor(inputs) is not None
