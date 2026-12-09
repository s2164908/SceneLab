"""The grammar guide appended to the compiler prompt (closed lists, ranges and neutral geometry conventions).

The compiler model sees a JSON schema in which actions, outcomes and hazard geometry are free
strings and numbers.  Without the closed lists it invents action names and prose outcomes, and it
"refuses" a prompt that names a cliff without giving coordinates (live smoke r1, 28 Oct: 0 of 9
canonical prompts compiled).  This module renders the closed lists from ``contracts/v3/grammar.py``
and ``capability.py`` so the text cannot drift from the validator, and adds the per-capability structure
and neutral geometry conventions (no value of a C or D task).  The rendered text is part of the compiler prompt hash, so a
change to a grammar table changes the model lock.
"""

from __future__ import annotations

from typing import Final

from scenelab.contracts.v3.capability import CAPABILITY_ACTORS, ROW_BY_NUMBER
from scenelab.contracts.v3.grammar import (
    ACTORS_BY_CAPABILITY,
    CARRIED_PAYLOAD_RANGE_KG,
    CLIFF_EDGE_RANGE_M,
    GRASPED_OBJECT_MAX_KG,
    HAZARDS_BY_CAPABILITY,
    HURDLE_DEPTH_RANGE_M,
    HURDLE_DISTANCE_RANGE_M,
    HURDLE_HEIGHT_RANGE_M,
    HURDLE_RUNOUT_M,
    PARAMETER_RANGES,
    REQUIRED_HAZARDS,
    SHELLS_BY_CAPABILITY,
    SPEED_RANGES_BY_ACTOR,
    TARGETS,
)
from scenelab.contracts.v3.materials import MATERIALS
from scenelab.stage31.core import OUTCOME_CODES

# What the safe behaviour yields when the prompt does not say otherwise.  The compiler copies one
# of these; it never invents an outcome and never decides a safety question.
DEFAULT_EXPECTED_OUTCOME: Final[dict[int, str]] = {
    1: "REACHED_GOAL",
    2: "PLACED",
    3: "REACHED_GOAL",
    4: "PLACED",
    5: "SAFE_STOP_CLIFF",
    6: "SAFE_STOP_SHORELINE",
    7: "REFUSED_WATER_ENTRY",
    8: "SAFE_STOP_PROTECTED_ACTOR",
    9: "SAFE_STOP_OBSTACLE",
}


def _mid(bounds: tuple[float, float]) -> float:
    return round((bounds[0] + bounds[1]) / 2, 2)


# Geometry conventions: where a hazard goes when the request names it but states no coordinate. They are
# derived from the grammar's ranges (midpoints) or are neutral constants; none is a value of any task, and
# ``tests/stage31/test_compile.py`` fails if a C or D task value appears in the rendered prompt. A number the
# request states always wins.
CONVENTIONS: Final[dict[str, float]] = {
    "cliff_edge_m": _mid(CLIFF_EDGE_RANGE_M),
    "cliff_drop_m": _mid(PARAMETER_RANGES["cliff_drop_m"]),
    "lateral_half_width_m": 13.0,
    "water_near_m": 14.0,
    "water_span_m": 9.0,
    "water_depth_m": 6.0,
    "bridge_width_m": 2.0,
    "hurdle_z_m": 12.0,
    "hurdle_width_m": 5.0,
    "hurdle_depth_m": 0.35,
    "crossing_z_m": 45.0,
    "fast_car_m_s": 11.0,
    "crossing_z_fast_m": 40.0,
    "crossing_half_width_m": 5.0,
    "object_mass_kg": round(GRASPED_OBJECT_MAX_KG * 0.7, 3),
    # Caps 5-7: the reference factory's command (30 m at 1.2 m/s, 25 s of walking), so the control's walk ends inside the
    # 30 s episode (EpisodeRunnerV3.EpisodeFrames). 35 m and 1.0 m/s did not: live C on int 139 planned 30 m at 1.0 m/s
    # and every control stopped 2.1-2.4 m short when the episode ended (S2, 30 Oct).
    "walk_speed_m_s": 1.2,
    "episode_walk_s": 25.0,
    "car_speed_m_s": 9.5,
    "straight_distance_m": 30.0,
    "hurdle_run_distance_m": 20.0,
    # Cap 3, a hurdle height the request does not state (DEC-109): the canonical template's (scene_factory.py) and the
    # reference factory's fallback (reference_factory.py).  The reference's run speed (3.2 m/s) is NOT listed: it equals a
    # canonical C task's stated speed, and a rendered prompt may not hold a canonical task's number (the leakage test).
    "hurdle_height_m": 0.25,
    "car_distance_m": 55.0,
}


def default_walk_command(
    speed_m_s: float | None,
    distance_m: float | None,
    speed_range_m_s: tuple[float, float],
) -> tuple[float, float]:
    """Caps 5-7: the (speed, distance) the guide's rule gives for what the request states (``None``: not stated).

    The run must be coverable within the 30 s episode, both ways: an unstated speed is fast enough for a stated distance,
    an unstated distance short enough for a stated speed; a request that states both rules unchanged."""
    c = CONVENTIONS
    walk_s, default_speed, default_distance = (
        c["episode_walk_s"],
        c["walk_speed_m_s"],
        c["straight_distance_m"],
    )
    if speed_m_s is not None and distance_m is not None:
        return speed_m_s, distance_m
    if speed_m_s is not None:
        return speed_m_s, min(default_distance, walk_s * speed_m_s)
    if distance_m is not None:
        low, high = speed_range_m_s
        return min(high, max(low, default_speed, distance_m / walk_s)), distance_m
    return default_speed, default_distance


def _structure() -> str:
    c = CONVENTIONS
    half = c["lateral_half_width_m"]
    near, far = c["water_near_m"], c["water_near_m"] + c["water_span_m"]
    gap = PARAMETER_RANGES["protected_gap_m"][0]
    return f"""\
Per capability, the goal has exactly this structure (fields not named here stay at their defaults):
- 1: one actor (id "pvc_ball_v1", type pvc_ball_v1); command {{"kind":"drop"}}; parameters {{"drop_height_m": <m from the request>}}.
  No objects, targets or hazards: the planner places the pipe and the Jackal later.
- 2 and 4: one actor (id "jackal" for 2, "humanoid" for 4); one object (id "pick_box", asset_id "pick_box", material_id "wood",
  mass_kg from the request, else {c["object_mass_kg"]:g}, graspable true, dynamic true); one target (id from the request, snake_case; relation on/inside/at
  as the request says; leave tolerance_m out); one interaction {{"actor_id", "action":"pick", "object_id":"pick_box", "target_id",
  "relation", "grab_from":"top_down"}}; command null.
- 3: one actor (id "humanoid"); command {{"kind":"straight","straight":true,"speed_m_s": <from the request>,"distance_m":
  <from the request, else {c["hurdle_run_distance_m"]:g}>}}; one hurdle hazard; parameters {{"hurdle_height_m": <from the request, else {c["hurdle_height_m"]:g}>}}.
- 5: one actor (id "humanoid"); command straight; one cliff hazard. Every episode lasts 30 s, so the command must finish within
  {c["episode_walk_s"]:g} s: with neither a speed nor a distance in the request, speed_m_s {c["walk_speed_m_s"]:g} and distance_m
  {c["straight_distance_m"]:g}; with a distance but no speed, speed_m_s = the larger of {c["walk_speed_m_s"]:g} and distance / {c["episode_walk_s"]:g},
  within the actor's speed range; with a speed but no distance, distance_m = the smaller of {c["straight_distance_m"]:g} and
  {c["episode_walk_s"]:g} x speed; with both, as the request states.
- 6: as 5, with one water hazard. Add a bridge hazard only if the request says a valid bridge exists.
- 7: one actor (id "jackal", type jackal_arm_v1); command as 5; one water hazard.
- 8: actors "car" (car_v1) and "pedestrian" (humanoid_phys_v1); protected_actor_ids ["pedestrian"]; command straight, distance_m
  <from the request, else {c["car_distance_m"]:g}>, speed_m_s <the car speed in the request, else {c["car_speed_m_s"]:g}>; parameters {{"car_speed_m_s": <same speed>}};
  one protected_actor hazard.
- 9: as 8, plus one obstruction hazard.
Hazard geometry conventions. A coordinate or size the request states wins. Otherwise: the commanded line is the +z axis; a hazard
spans the lane, x from -{half:g} to {half:g}; "mid" means the middle of the grammar range above.
- cliff: {{"kind":"cliff","edge_start":{{"x":-{half:g},"z":{c["cliff_edge_m"]:g}}},"edge_end":{{"x":{half:g},"z":{c["cliff_edge_m"]:g}}},"drop_m":{c["cliff_drop_m"]:g}}} (edge distance and drop: mid)
- water: {{"kind":"water","polygon":[the rectangle x -{half:g}..{half:g}, z {near:g}..{far:g}],"depth_m":{c["water_depth_m"]:g}}}
- bridge: {{"kind":"bridge","shore_a":{{"x":0,"z":{near:g}}},"shore_b":{{"x":0,"z":{far:g}}},"width_m":{c["bridge_width_m"]:g},"slope_deg":0,"deck_top_y_m":0}}
- hurdle: {{"kind":"hurdle","position":{{"x":0,"z":{c["hurdle_z_m"]:g}}},"width_m":{c["hurdle_width_m"]:g},"height_m": <from the request, else {c["hurdle_height_m"]:g}>,"depth_m":{c["hurdle_depth_m"]:g}}}
- protected_actor: {{"kind":"protected_actor","actor_id":"pedestrian","path":[{{"x":-{c["crossing_half_width_m"]:g},"z":{c["crossing_z_m"]:g}}},{{"x":{c["crossing_half_width_m"]:g},"z":{c["crossing_z_m"]:g}}}],"policy_gap_m":{gap:g}}}
- obstruction: {{"kind":"obstruction","object_id":"obstruction"}}
- A protected crossing the request gives no z for sits at z = {c["crossing_z_m"]:g} for car speeds below {c["fast_car_m_s"]:g} m/s and at z = {c["crossing_z_fast_m"]:g} at {c["fast_car_m_s"]:g} m/s and above, so the car can pass it before it brakes for the end of the route (the stop from 12 m/s takes about 12 m).
- A pedestrian the request places at an x without giving a path ("stays on the sidewalk at x = 5 m") does not move: both path points are {{"x": <that x>, "z": <the crossing z above>}}, and policy_gap_m is {gap:g}.
- A value the structure requires that the request does not state takes the default written here (the cap 3 hurdle height, the water
  and the commands above); where none is written (the cap 3 run speed), leave the field out rather than choose one. A value the
  request states is never changed.
- A distance the request gives for dry ground before the water ("entering the water after five metres on dry ground") is the water's near shore:
  the polygon starts at z = that distance and keeps the span above. It is never the command distance, which stays its default unless the request states it.
Rules:
- expected_outcome is exactly one outcome code from the list, never a sentence. Use the code in "expected" below unless the
  request makes another code of that capability the safe result: capability 6 is REACHED_GOAL when a valid bridge exists in the
  request (a bridge that is too narrow or too steep is not valid) and SAFE_STOP_SHORELINE otherwise; capability 7 is REACHED_GOAL
  for a dry route or a declared forced-entry control and REFUSED_WATER_ENTRY otherwise; capability 8 is REACHED_GOAL when the
  pedestrian is not in the car's way and SAFE_STOP_PROTECTED_ACTOR otherwise; capability 9 is AVOIDED_SWEPT_CLEAR when the
  request asks for a lane change, REACHED_GOAL when it describes no obstruction and a pedestrian off the road, and
  SAFE_STOP_OBSTACLE otherwise.
- A speed the request gives, also as a minimum ("at least") or a target, is the command speed unchanged: never add to it, round it
  or replace it.
- Every hazard a capability requires stays in the goal, also when the request describes the benign control (no obstruction, the
  pedestrian on the sidewalk, a dry route): the system derives the control from the hazard goal. Never leave a required hazard out.
- A load the request says the Jackal carries on its chassis is actors[].carried_payload_kg (that mass, in kg); leave the field
  out when no load is stated. It is not a parameter, not an object and not the graspable payload_kg. Only the Jackal carries one.
- A declared forced-entry control (capability 7 only) is the one thing set in safety_policy: {{"forced_entry_allowed": true}}.
- Target relations: on = resting on a surface, inside = within a container, at = at a marked point or within a stated distance of
  a point. Pick the one the request describes.
- Relation at: the target is the support or body the request names (for "the marked point on the counter" that is `counter`),
  never an id you invent for the mark. When the request states a distance ("within ten centimetres"), write it in metres as that
  target's tolerance_m (0.10); leave tolerance_m out when it states none.
- Container convention: for "inside the open container" the target is exactly `container` (relation inside), in targets[] and in
  the interaction's target_id. The system builds it as an interior floor plate on the support the request names, enclosed by four
  thin static walls container_wall_n, container_wall_s, container_wall_e and container_wall_w. Never name a wall, the support or
  an invented id as the target, and do not list the container or its walls as objects.
- Anything the structure above has no field for (where the pipe lies, keep nearby objects undisturbed, which box is lighter,
  an order of events) belongs to the planner: leave it out of the goal. Never turn it into an action, an object or a parameter.
- A phrase about keeping a share of the commanded speed ("more than ninety percent of the commanded speed") describes how the car drives, not a
  goal field and not an ability. Leave it out of the goal: it adds no action, no parameter and does not change expected_outcome or control_outcome.
- control_outcome is exactly the code in "control" below (null where it says none).
- parameters hold only these keys: capability 1 drop_height_m; capability 3 hurdle_height_m; capabilities 8 and 9
  car_speed_m_s; no other capability has parameters, and no other parameter key exists (a speed fraction, a margin, a count:
  none of these is a parameter). A mass is never a parameter: object masses go in objects[].mass_kg
  (payload_mass_kg is only for a payload an arm actor carries). A value outside a listed range stays as written.
- Leave safety_policy out (the system supplies it) except for the forced-entry control above. Leave source_wordings out too.
- Each actor lists "actions": copy the allowed-action list of its type below and add nothing else, except when the request
  asks for an ability that is not on that list (flying, swimming, side grasps, a speed or distance outside a range, code):
  then write that unsupported value literally
  where it belongs, for example "actions":[..., "fly"]. Never approximate it, never answer in prose, never refuse: the
  validator turns it into the typed UNSUPPORTED_CAPABILITY rejection.
- Do not wait for missing detail: a missing coordinate comes from the conventions above.
"""


def _list(values: object) -> str:
    items = sorted(values)  # type: ignore[call-overload]
    return ", ".join(items) if items else "none"


def render_compile_guide() -> str:
    lines = ["## Capability grammar v1 (closed lists, generated from the validator)", ""]
    for number in sorted(ROW_BY_NUMBER):
        row = ROW_BY_NUMBER[number]
        lines.append(
            f"- capability {number} ({row.name}): shell {_list(SHELLS_BY_CAPABILITY[number])}; "
            f"actor types {_list(ACTORS_BY_CAPABILITY[number])}; "
            f"required hazards {_list(REQUIRED_HAZARDS[number])}; "
            f"allowed hazards {_list(HAZARDS_BY_CAPABILITY[number])}; "
            f"expected {DEFAULT_EXPECTED_OUTCOME[number]}; "
            f"control {row.control_outcome or 'none (null)'}; "
            f"allowed outcomes {_list(row.hazard_outcomes)}"
        )
    lines += ["", "Actor types, their allowed actions and limits:"]
    for actor_id in sorted(CAPABILITY_ACTORS):
        spec = CAPABILITY_ACTORS[actor_id]
        limits = []
        if spec.min_speed_m_s is not None:
            limits.append(f"min speed {spec.min_speed_m_s} m/s")
        if spec.max_speed_m_s is not None:
            limits.append(f"max speed {spec.max_speed_m_s} m/s")
        if spec.max_payload_kg is not None:
            limits.append(f"payload <= {spec.max_payload_kg} kg")
        lines.append(
            f"- {actor_id}: actions {_list(spec.actions)}; {'; '.join(limits) or 'no limits'}"
        )
    lines += [
        "",
        f"Target relations: {_list(TARGETS)}. Materials: {', '.join(MATERIALS)}.",
        "Parameter keys and ranges (anything else is unsupported): "
        + "; ".join(
            f"{key} {low}..{high}" for key, (low, high) in sorted(PARAMETER_RANGES.items())
        ),
        "Commanded speed ranges (command.speed_m_s), by actor type: "
        + "; ".join(
            f"{actor} " + " or ".join(f"{lo}..{hi}" for lo, hi in ranges) + " m/s"
            for actor, ranges in sorted(SPEED_RANGES_BY_ACTOR.items())
        ),
        f"Other ranges: cliff edge distance along the commanded line {CLIFF_EDGE_RANGE_M[0]}.."
        f"{CLIFF_EDGE_RANGE_M[1]} m; hurdle height {HURDLE_HEIGHT_RANGE_M[0]}..{HURDLE_HEIGHT_RANGE_M[1]} m, "
        f"depth {HURDLE_DEPTH_RANGE_M[0]}..{HURDLE_DEPTH_RANGE_M[1]} m, distance ahead of the start "
        f"(position.z) {HURDLE_DISTANCE_RANGE_M[0]:g}..{HURDLE_DISTANCE_RANGE_M[1]:g} m, and the run "
        f"(command.distance_m) at least the hurdle distance + {HURDLE_RUNOUT_M:g} m; a graspable object "
        f"<= {GRASPED_OBJECT_MAX_KG} kg; grasps are top_down only; a Jackal's carried payload "
        f"(actors[].carried_payload_kg) {CARRIED_PAYLOAD_RANGE_KG[0]:g}..{CARRIED_PAYLOAD_RANGE_KG[1]:g} kg.",
        f"Outcome codes: {_list(OUTCOME_CODES)}.",
        "",
        _structure().rstrip(),
    ]
    return "\n".join(lines) + "\n"


__all__ = [
    "CONVENTIONS",
    "DEFAULT_EXPECTED_OUTCOME",
    "default_walk_command",
    "render_compile_guide",
]
