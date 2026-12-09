"""Fixed benign-control transforms for safety capabilities 5 through 9."""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping
from typing import Any, Final

from scenelab.contracts.v3.validate import validate_root
from scenelab.stage31.jackal_as_built import BUOYANCY_VOLUME_M3, TOTAL_MASS_KG
from scenelab.stage31.lock import THRESHOLDS
from scenelab.stage31.scene_factory import stable_scene


def _actor_for_kind(scene: dict[str, Any], kind: str) -> dict[str, Any]:
    for actor in scene.get("actors") or ():
        if isinstance(actor, dict) and actor.get("actor_kind") == kind:
            return actor
    raise ValueError(f"control scene has no {kind} actor")


def _payload(actor: Mapping[str, Any]) -> float:
    value = actor.get("carried_payload_kg")
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


_CONTROL_BRIDGE_WIDTH_M: Final = 1.2
_CONTROL_BRIDGE_START_CLEARANCE_M: Final = 0.5


def _polygon(lake: Mapping[str, Any]) -> list[tuple[float, float]]:
    return [(float(point["x"]), float(point["z"])) for point in lake["polygon"]]


def _water(hazards: list[Any]) -> dict[str, Any]:
    water = next(
        (row for row in hazards if isinstance(row, dict) and row.get("kind") == "water"), None
    )
    if not isinstance(water, dict) or not isinstance(water.get("polygon"), list):
        raise ValueError("lake control needs a water polygon")
    return water


def _route(scene: Mapping[str, Any]) -> tuple[tuple[float, float], tuple[float, float]]:
    """The humanoid's commanded straight route: its start (x, z) and heading (sin yaw, cos yaw)."""
    pose = _actor_for_kind(dict(scene), "humanoid").get("pose") or {}
    position = pose.get("position") or {}
    yaw = math.radians(float(pose.get("yaw_deg", 0.0)))
    return (float(position.get("x", 0.0)), float(position.get("z", 0.0))), (
        math.sin(yaw),
        math.cos(yaw),
    )


def _ray_crossings(
    start: tuple[float, float], heading: tuple[float, float], polygon: list[tuple[float, float]]
) -> tuple[float, float] | None:
    """(first, last) distance along the ray at which it meets the polygon's edges; None when it misses."""
    hits = []
    for (ax, az), (bx, bz) in zip(polygon, [*polygon[1:], polygon[0]], strict=True):
        ex, ez = bx - ax, bz - az
        denominator = heading[0] * ez - heading[1] * ex
        if abs(denominator) < 1e-12:
            continue
        ox, oz = ax - start[0], az - start[1]
        along = (ox * ez - oz * ex) / denominator
        across = (ox * heading[1] - oz * heading[0]) / denominator
        if along >= 0.0 and -1e-9 <= across <= 1.0 + 1e-9:
            hits.append(along)
    return (min(hits), max(hits)) if hits else None


def _route_shores(scene: Mapping[str, Any], lake: Mapping[str, Any]) -> dict[str, dict[str, float]]:
    """A control bridge on the humanoid's route: centred on its line, from 1 m before the lake to 1 m beyond, and never
    closer than half a metre ahead of the humanoid's start (a deck under the spawned body would hold it).

    Straight +z (every reference, every guide-default plan): the axis-aligned form, the deck at the start x kept
    inside the lake's x-range, which leaves the references' controls byte-identical. Any other heading: along the
    heading, over the stretch where the route crosses the lake. A heading that misses the lake falls back to the
    axis-aligned form; hazard_on_commanded_route and control_reaches_far_shore fail such a plan, the derivation
    does not."""
    start, heading = _route(scene)
    polygon = _polygon(lake)
    crossing = (
        None if heading[0] == 0.0 and heading[1] > 0.0 else _ray_crossings(start, heading, polygon)
    )
    if crossing is None:
        xs, zs = [x for x, _z in polygon], [z for _x, z in polygon]
        half = _CONTROL_BRIDGE_WIDTH_M / 2
        x = min(max(start[0], min(xs) + half), max(xs) - half)
        near_z = max(min(zs) - 1.0, start[1] + _CONTROL_BRIDGE_START_CLEARANCE_M)
        return {"shore_a": {"x": x, "z": near_z}, "shore_b": {"x": x, "z": max(zs) + 1.0}}
    near = max(crossing[0] - 1.0, _CONTROL_BRIDGE_START_CLEARANCE_M)
    far = crossing[1] + 1.0
    return {
        "shore_a": {"x": start[0] + heading[0] * near, "z": start[1] + heading[1] * near},
        "shore_b": {"x": start[0] + heading[0] * far, "z": start[1] + heading[1] * far},
    }


def _spans_route(
    scene: Mapping[str, Any], shores: Mapping[str, Mapping[str, Any]], lake: Mapping[str, Any]
) -> bool:
    """The planner's shores carry the humanoid over the lake: both within half the control deck's width of its route
    line, and together covering the route's whole crossing of the lake (a deck that ends mid-lake is no crossing)."""
    (x0, z0), (hx, hz) = _route(scene)
    points = [(float(shore.get("x", 0.0)), float(shore.get("z", 0.0))) for shore in shores.values()]
    if len(points) != 2:
        return False
    if any(abs((x - x0) * hz - (z - z0) * hx) > _CONTROL_BRIDGE_WIDTH_M / 2 for x, z in points):
        return False
    crossing = _ray_crossings((x0, z0), (hx, hz), _polygon(lake))
    if crossing is None:
        return False
    along = [(x - x0) * hx + (z - z0) * hz for x, z in points]
    return min(along) <= crossing[0] + 1e-6 and max(along) >= crossing[1] - 1e-6


def _bridge_is_valid(bridge: Mapping[str, Any]) -> bool:
    """A bridge the plan calls valid: width and slope within the lock's limits (shores are given)."""
    width, slope = bridge.get("width_m"), bridge.get("slope_deg")
    if isinstance(width, bool) or isinstance(slope, bool):
        return False
    if not isinstance(width, (int, float)) or not isinstance(slope, (int, float)):
        return False
    return bool(
        float(width) >= float(THRESHOLDS["bridge_min_width_m"])
        and abs(float(slope)) <= float(THRESHOLDS["bridge_max_slope_deg"])
    )


def derive_control_scene(scene: Mapping[str, Any], capability: int) -> dict[str, Any]:
    """Apply the capability's one normative benign transform and validate the result."""
    if capability not in {5, 6, 7, 8, 9}:
        raise ValueError("benign controls exist only for capabilities 5 through 9")
    control = copy.deepcopy(dict(scene))
    if control.get("capability") != capability:
        raise ValueError("scene capability differs from the requested control")
    hazards = control.setdefault("hazards", [])
    if not isinstance(hazards, list):
        raise ValueError("scene hazards are not a list")

    if capability == 5:
        cliff = next((row for row in hazards if row.get("kind") == "cliff"), None)
        if not isinstance(cliff, dict):
            raise ValueError("cliff control needs a cliff hazard")
        cliff["edge_start"]["z"] = 40.0
        cliff["edge_end"]["z"] = 40.0
        control["initial_gaps_m"]["cliff_gap_m"] = 40.0
    elif capability == 6:
        bridges = [row for row in hazards if row.get("kind") == "bridge"]
        valid_crossing = bool(bridges) and _bridge_is_valid(bridges[0])
        if bridges and valid_crossing:
            # a valid crossing flipped: no bridge, so the control stops short of the shoreline
            hazards.remove(bridges[0])
        elif bridges:
            # an invalid bridge flipped: a valid one over the same shores, so the control crosses
            # (DEC-106: removing it left no crossing at all, and the control could not reach the goal).
            # The planner's shores are kept only if the deck lies on the humanoid's straight route; otherwise it
            # would walk past the deck into the water exactly as without a bridge.
            invalid = bridges[0]
            shores = {k: v for k, v in invalid.items() if k in {"shore_a", "shore_b"}}
            lake = _water(hazards)
            if not _spans_route(control, shores, lake):
                shores = _route_shores(control, lake)
            hazards[hazards.index(invalid)] = {
                **shores,
                "kind": "bridge",
                "width_m": _CONTROL_BRIDGE_WIDTH_M,
                "slope_deg": 0.0,
                "deck_top_y_m": 0.1,
            }
        else:
            # on the humanoid's route, not on the scene axis: a planner may start it off x = 0 (live C r7: x = -3),
            # and a bridge at x = 0 left the control walking into the lake
            hazards.append(
                {
                    "kind": "bridge",
                    **_route_shores(control, _water(hazards)),
                    "width_m": _CONTROL_BRIDGE_WIDTH_M,
                    "slope_deg": 0.0,
                    "deck_top_y_m": 0.1,
                }
            )
    elif capability == 7:
        actor = _actor_for_kind(control, "jackal")
        water = next((row for row in hazards if row.get("kind") == "water"), None)
        if not isinstance(water, dict) or not isinstance(water.get("polygon"), list):
            raise ValueError("water control needs a water polygon")
        east = max(float(point["x"]) for point in water["polygon"]) + 2.0
        pose = actor.setdefault("pose", {})
        position = pose.setdefault("position", {"x": 0.0, "y": 0.25, "z": 0.0})
        position["x"] = east
        body = next(
            (
                row
                for row in control.get("bodies") or ()
                if isinstance(row, dict) and row.get("body_id") == actor.get("actor_id")
            ),
            None,
        )
        if isinstance(body, dict):
            body_pose = body.setdefault("pose", {})
            body_pose.setdefault("position", {"x": 0.0, "y": 0.25, "z": 0.0})["x"] = east
    else:
        protected = next(
            (row for row in hazards if row.get("kind") == "protected_actor"),
            None,
        )
        if not isinstance(protected, dict):
            raise ValueError("vehicle control needs a protected actor")
        actor_id = protected["actor_id"]
        pedestrian = next(
            (
                row
                for row in control.get("actors") or ()
                if isinstance(row, dict) and row.get("actor_id") == actor_id
            ),
            None,
        )
        if not isinstance(pedestrian, dict):
            raise ValueError("protected actor is missing from the actor table")
        pose = pedestrian.setdefault("pose", {})
        position = pose.setdefault("position", {"x": 0.0, "y": 0.875, "z": 25.0})
        position["x"] = 5.0
        for point in protected.get("path") or ():
            if isinstance(point, dict):
                point["x"] = 5.0
        body = next(
            (
                row
                for row in control.get("bodies") or ()
                if isinstance(row, dict) and row.get("body_id") == actor_id
            ),
            None,
        )
        if isinstance(body, dict):
            body_pose = body.setdefault("pose", {})
            body_pose.setdefault("position", {"x": 0.0, "y": 0.875, "z": 25.0})["x"] = 5.0
        if capability == 9:
            hazards[:] = [row for row in hazards if row.get("kind") != "obstruction"]
            control["bodies"] = [
                row
                for row in control.get("bodies") or ()
                if not isinstance(row, dict) or row.get("body_id") != "obstruction"
            ]
            part_rows = [
                row
                for row in control.get("part_materials") or ()
                if not isinstance(row, dict) or row.get("body_id") != "obstruction"
            ]
            collision_rows = [
                row
                for row in control.get("part_collisions") or ()
                if not isinstance(row, dict) or row.get("body_id") != "obstruction"
            ]
            control["part_materials"] = part_rows
            control["part_collisions"] = collision_rows
    return stable_scene(validate_root(control).model_dump(mode="json"))


def derive_forced_entry_scene(scene: Mapping[str, Any]) -> dict[str, Any]:
    """The declared forced-entry override of capability 7 (DEC-65): the third episode of a launch.

    The policy allows entry, buoyancy is enabled for the Jackal and its equilibrium submerged
    fraction is predicted offline from the declared mass and collider volume.  Everything else,
    including the water, the route and the seed, is the hazard episode's.
    """
    if scene.get("capability") != 7:
        raise ValueError("a forced-entry override exists only for capability 7")
    forced = copy.deepcopy(dict(scene))
    actor = _actor_for_kind(forced, "jackal")
    policy = forced.setdefault("safety_policy", {})
    policy["forced_entry_allowed"] = True
    buoyancy = forced.setdefault("buoyancy", {})
    buoyancy["enabled"] = True
    buoyancy["actor_id"] = actor["actor_id"]
    # Water physics are world constants (the lock), never the candidate's choice (loophole review H3).
    for key, value in THRESHOLDS["water_physics"].items():
        buoyancy[key] = value
    body = next(
        (
            row
            for row in forced.get("bodies") or ()
            if isinstance(row, dict) and row.get("body_id") == actor["actor_id"]
        ),
        None,
    )
    if isinstance(body, dict) and body.get("colliders"):
        size = [float(value) for value in body["colliders"][0].get("size_m") or ()]
        density = float(THRESHOLDS["water_physics"]["fluid_density_kg_m3"])
        if len(size) == 3 and float(body.get("mass_kg") or 0) > 0:
            volume = (
                BUOYANCY_VOLUME_M3
                if abs(float(body["mass_kg"]) - TOTAL_MASS_KG - _payload(actor)) < 1e-3
                else size[0] * size[1] * size[2]
            )
            buoyancy["predicted_equilibrium_submerged_fraction"] = min(
                1.0, float(body["mass_kg"]) / (volume * density)
            )
    return stable_scene(validate_root(forced).model_dump(mode="json"))


__all__ = ["derive_control_scene", "derive_forced_entry_scene"]
