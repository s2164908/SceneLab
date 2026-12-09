"""DM3 blocked(0) with the NavMesh clearance (05 section 11.2; D5), on made-up geometry only.

The path at t = 0 must keep the clearance the NavMesh keeps from what it baked (agent radius less the voxel
size: 0.335 m for the Jackal, 0.425 m for the humanoid's placeholder radius); an obstacle missing from the bake
(D5) shows as a path closer than that.  The clearance is a distance to the footprint, so it has rounded corners,
and an object the agent passes under or over is skipped.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from scenelab.verify_v2.registry import gates_for
from scenelab.verify_v2.traces import NavSample, ObjectSample
from tests.verify_v2.test_dm_verifier import family, verify
from tests.verify_v2.trace_support import kinematic_trace


def _gate(
    name: str,
    path: list[tuple[float, float]],
    box: dict[str, float],
    *,
    y: float = 0.5,
    half_y: float = 0.4,
) -> Any:
    """The gate result for a t = 0 path (first point = the robot's position) and one box on the floor."""
    spec, goal, cat = family(name)
    trace = kinematic_trace(spec, cat)
    rid = sorted(spec.robots)[0]
    nav0 = next(s for s in trace.nav if s.t == 0.0 and s.robot_id == rid)
    start, corners = path[0], path[1:]
    moved = NavSample.model_validate(
        {
            **nav0.model_dump(),
            "position": {"x": start[0], "y": 0.0, "z": start[1]},
            "corners": [{"x": x, "y": 0.0, "z": z} for x, z in corners],
        }
    )
    obstacle = ObjectSample.model_validate(
        {
            "t": 0.0,
            "id": "obstacle_01",
            "center": {"x": box["cx"], "y": y, "z": box["cz"]},
            "half_extents": {"x": box["hx"], "y": half_y, "z": box["hz"]},
            "yaw_deg": 0.0,
        }
    )
    others = tuple(s for s in trace.nav if s is not nav0)
    custom = dataclasses.replace(trace, nav=(moved, *others), objects=(obstacle,))
    return verify(spec, goal, cat, trace=custom)["H.dyn_blocked_at_start"]


CHAIR = {"cx": 0.0, "cz": 0.0, "hx": 0.2, "hz": 0.2}


def _clearance() -> float:
    """The Jackal's NavMesh clearance: agent radius less one voxel (0.43 m since DEC-46)."""
    params = next(g for g in gates_for("room/jackal") if g.gate == "H.dyn_blocked_at_start").params
    return params["radius_jackal_m"] - params["voxel_m"]


def test_an_obstacle_missing_from_the_bake_shows_as_a_path_closer_than_the_clearance() -> None:
    """D5: a baked path keeps the clearance from the chair; with the chair left out of the bake it can
    pass closer (at the 0.36 m radius: 0.386 m baked, 0.292 m with the chair left out)."""
    c = _clearance()
    near = _gate("apartment", [(-2.0, 0.2 + c - 0.05), (2.0, 0.2 + c - 0.05)], CHAIR)
    assert near.passed is False and "obstacle_01" in near.subject_ids
    far = _gate("apartment", [(-2.0, 0.2 + c + 0.05), (2.0, 0.2 + c + 0.05)], CHAIR)
    assert far.passed is True


def test_the_clearance_has_rounded_corners() -> None:
    """A path that passes a box's corner diagonally just beyond the clearance keeps it; a box grown by the
    clearance on every side would have contained it."""
    c = _clearance()
    line = 0.4 + (c + 0.025) * 2**0.5  # x + z = line passes c + 0.025 m from the corner (0.2, 0.2)
    assert line < 2 * (0.2 + c)  # ... and through the square grown by c
    path = [(1.5, line - 1.5), (-0.5, line + 0.5)]
    assert _gate("apartment", path, CHAIR).passed is True


def test_an_object_above_the_agent_does_not_block_it() -> None:
    """A wall cabinet whose underside is above the Jackal's height (0.30 m) can be 0.16 m from the path."""
    path = [(-2.0, 0.2 + 0.16), (2.0, 0.2 + 0.16)]
    assert _gate("apartment", path, CHAIR, y=1.5, half_y=0.3).passed is True
    assert _gate("apartment", path, CHAIR, y=0.4, half_y=0.4).passed is False


def test_an_object_below_the_climb_height_does_not_block_it() -> None:
    """A rug (top at 0.02 m) can be crossed."""
    path = [(-2.0, 0.0), (2.0, 0.0)]
    assert _gate("apartment", path, CHAIR, y=0.01, half_y=0.01).passed is True
    assert _gate("apartment", path, CHAIR, y=0.2, half_y=0.2).passed is False


def test_the_humanoid_keeps_the_larger_clearance() -> None:
    """0.45 m radius less the 0.025 m voxel: a path 0.40 m from the box is blocked, one 0.45 m away is not."""
    assert (
        _gate(
            "street_yard", [(-2.0, 0.2 + 0.40), (2.0, 0.2 + 0.40)], CHAIR, y=0.9, half_y=0.9
        ).passed
        is False
    )
    assert (
        _gate(
            "street_yard", [(-2.0, 0.2 + 0.45), (2.0, 0.2 + 0.45)], CHAIR, y=0.9, half_y=0.9
        ).passed
        is True
    )


@pytest.mark.parametrize("name", ["apartment", "street_yard"])
def test_the_canonical_fixtures_stay_clear(name: str) -> None:
    spec, goal, cat = family(name)
    assert verify(spec, goal, cat)["H.dyn_blocked_at_start"].passed is True


def test_an_incomplete_path_hints_the_openings_too_narrow_for_the_navmesh() -> None:
    """D15: with the kitchen door narrowed below the Jackal's NavMesh diameter (2 x 0.36 m) the t = 0
    path is partial, and the gate points at that opening's width (measured, not a repair)."""
    spec, goal, cat = family("apartment")
    trace = kinematic_trace(spec, cat)
    rid = sorted(spec.robots)[0]
    nav0 = next(s for s in trace.nav if s.t == 0.0 and s.robot_id == rid)
    partial = NavSample.model_validate({**nav0.model_dump(), "path_status": "partial"})
    custom = dataclasses.replace(trace, nav=(partial, *(s for s in trace.nav if s is not nav0)))
    opened = {oid: o.width_m for oid, o in spec.shell.openings.items()}
    door = next(iter(sorted(opened)))
    raw = spec.model_dump(mode="json")
    raw["shell"]["openings"][door]["width_m"] = 0.4
    narrowed = type(spec).model_validate(raw)
    gate = verify(narrowed, goal, cat, trace=custom)["H.dyn_blocked_at_start"]
    assert gate.passed is False and gate.subject_ids == [rid]
    assert f"/shell/openings/{door}/width_m" in gate.pointer_hints
    wide = verify(spec, goal, cat, trace=custom)["H.dyn_blocked_at_start"]
    assert all(
        h.removeprefix("/shell/openings/").removesuffix("/width_m") in opened
        for h in wide.pointer_hints
    )
    assert f"/shell/openings/{door}/width_m" not in wide.pointer_hints or opened[door] < 0.72


def test_an_object_offender_is_hinted_when_it_is_a_spec_object() -> None:
    spec, _, _ = family("apartment")
    near = _gate("apartment", [(-2.0, 0.2 + 0.292), (2.0, 0.2 + 0.292)], CHAIR)
    expected = ["/objects/obstacle_01"] if "obstacle_01" in spec.objects else []
    assert near.pointer_hints == expected  # an id outside the spec is named, never pointed at
