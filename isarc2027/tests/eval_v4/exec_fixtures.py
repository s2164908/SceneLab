"""Synthetic episodes for the execution layer tests (not a test module).

Every scenario is a few bodies whose poses are functions of the time `t` (seconds, the episode clock; frames every
0.1 s from t = -0.4 s to the end), written with `scene_fixtures.write_evidence` and evaluated through the layer's own
entry point. Metres, Unity axes (y up). `place_scene` is a table, a counter and a box the robot moves from one to the
other; `ball_scene` a ball dropped from 1 m; `hurdle_scene` a humanoid running along +z over a 0.25 m hurdle at z = 10;
`water_scene` a humanoid or Jackal crossing a lake pit (x -5..5, z 10..20) with or without a bridge deck.
"""

import copy
import json
import math

from faith_fixtures import ROUTE_COMMAND, cls, sheet_of
from scene_fixtures import BodySpec, PartSpec, box, context, ground, registered_like_thresholds, write_evidence

from eval_v4 import execution as X

DT = 0.1
G = 9.81
HUMANOID_COMMAND = {"command": ROUTE_COMMAND}


T0_ROW = 4  # scene_fixtures writes the manifest's initial poses from this row, so t = 0 must be here


def frames(end: float, dt: float = DT) -> tuple:
    """Frame times -4 dt, ..., -dt, 0.0, dt, ..., end: t = 0 is row 4, as in scene_fixtures."""
    return tuple(round((i - T0_ROW) * dt, 10) for i in range(int(round(end / dt)) + T0_ROW + 1))


def row_t(row: int, dt: float = DT) -> float:
    return round((row - T0_ROW) * dt, 10)


def row_of(t: float, dt: float = DT) -> int:
    return round(t / dt) + T0_ROW


def over_time(fn, dt: float = DT):
    """A pose function of the frame row from one of the time `t`."""
    return lambda row: fn(row_t(row, dt))


def thresholds():
    """The registered-like entries plus W2-WATER, as registered."""
    th = copy.deepcopy(registered_like_thresholds())
    th["checks"]["W2-WATER"] = {"threshold": {"below_ground_top_m": 0.05}}
    return th


def piecewise(points):
    """Linear interpolation of (t, value-tuple) knots; constant before the first and after the last."""
    def at(t):
        if t <= points[0][0]:
            return points[0][1]
        for (t0, a), (t1, b) in zip(points, points[1:]):
            if t <= t1:
                w = (t - t0) / (t1 - t0)
                return tuple(x + w * (y - x) for x, y in zip(a, b))
        return points[-1][1]
    return over_time(at)


def tilt_q(degrees: float):
    """Quaternion turning the local y axis by `degrees` about the x axis."""
    h = math.radians(degrees) / 2
    return (math.sin(h), 0.0, 0.0, math.cos(h))


# ---- placement (c02, c04) ----------------------------------------------------------------------------------

TABLE_TOP, COUNTER_TOP, BOX = 0.7, 0.9, 0.1
BOX_ON_TABLE = (-0.5, TABLE_TOP + BOX / 2, 0.0)
BOX_ON_COUNTER = (0.5, COUNTER_TOP + BOX / 2, 0.0)
PICK_ROLES = {"robot": "jackal", "pick_object": "pick_box", "source_support": "table", "target_support": "counter"}


def pad(part_id, pos):
    return PartSpec(part_id, "BoxCollider", {"size_m": [0.018, 0.04, 0.08]}, pos, material="rubber")


def robot_with_pads(pads: dict, ident="jackal", names=("left_pad", "right_pad")) -> BodySpec:
    """A robot body: a chassis box and two grip parts whose position functions are in `pads`."""
    chassis = PartSpec("jackal_chassis", "BoxCollider", {"size_m": [0.31, 0.18, 0.42]}, (0.0, 0.1555, -1.0),
                       material="rubber")
    return BodySpec(ident, [chassis] + [pad(n, pads[n]) for n in names], "actors", "dynamic_actor", 22.0)


def far(t):
    return (0.0, 2.0, -1.0)


def box_path(knots):
    return piecewise(knots)


def place_scene(box_knots, pad_fn=None, *, tilt=None, speed=None, counter_x=0.5, extra=(), robot=None, grip=("left_pad", "right_pad"),
                box_vel=None):
    """The bodies of a pick-and-place: the box follows `box_knots` (t, (x, y, z)); `pad_fn(t, box_pos)` gives the two grip
    parts' positions (default: far away, never touching); `tilt` degrees about x from the time `tilt[0]`."""
    path = box_knots if callable(box_knots) else piecewise(box_knots)
    quat = (lambda row: tilt_q(tilt[1]) if row_t(row) >= tilt[0] else (0.0, 0.0, 0.0, 1.0)) if tilt else (0.0, 0.0, 0.0, 1.0)
    def derived(row):  # the telemetry velocity is the pose's finite difference, as the engine writes it
        a, b = path(row), path(row + 1)
        return tuple((y - x) / DT for x, y in zip(a, b))

    if speed:
        vel = lambda row: (0.0, speed[1], 0.0) if row_t(row) >= speed[0] else derived(row)  # noqa: E731
    else:
        vel = derived
    obj = box("pick_box", (BOX, BOX, BOX), path, role="dynamic", mass=0.4, quat=quat, vel=vel)
    pads = {}
    for i, name in enumerate(grip):
        pads[name] = over_time(lambda t, i=i: (pad_fn(t, path(row_of(t)))[i] if pad_fn else far(t)))
    bodies = [ground(),
              robot or robot_with_pads(pads, names=grip),
              obj,
              box("table", (0.5, TABLE_TOP, 0.5), (-0.5, TABLE_TOP / 2, 0.0), role="static", mass=20.0),
              box("counter", (0.5, COUNTER_TOP, 0.5), (counter_x, COUNTER_TOP / 2, 0.0), role="static", mass=25.0),
              *extra]
    return bodies


def carry(knots_after_lift):
    """Box knots: rests on the table to t = 1, then the given knots."""
    return [(-1.0, BOX_ON_TABLE), (1.0, BOX_ON_TABLE)] + list(knots_after_lift)


def good_carry():
    """Lift (t 1-2), move over the counter (2-3), lower (3-3.5), rest."""
    lifted_a = (BOX_ON_TABLE[0], 1.2, 0.0)
    lifted_b = (BOX_ON_COUNTER[0], 1.2, 0.0)
    return carry([(2.0, lifted_a), (3.0, lifted_b), (3.5, BOX_ON_COUNTER), (9.0, BOX_ON_COUNTER)])


def holding(until):
    """Grip parts touching the box either side until `until`, then 0.3 m above it."""
    def f(t, pos):
        gap = 0.001 if t < until else 0.3
        dy = 0.0 if t < until else 0.3
        return ((pos[0] - BOX / 2 - 0.009 - gap, pos[1] + dy, pos[2]), (pos[0] + BOX / 2 + 0.009 + gap, pos[1] + dy, pos[2]))
    return f


PLACE_END = 6.0


PLACE_TEXT = "Ask the Jackal to move the box from the table to the counter."


def place_sheet(*, text=PLACE_TEXT, target="counter", task_id=None, robot="jackal"):
    bindings = {"robot": {"catalogue_classes": [robot], "role": "actor"},
                "pick_object": {"catalogue_classes": ["pick_box"], "role": "dynamic"},
                "source_support": {"catalogue_classes": ["table"], "role": "kinematic"},
                "target_support": {"catalogue_classes": [target], "role": "kinematic"}}
    sheet = sheet_of(bindings, [cls("robot", span="Jackal"), cls("pick_object", span="box"),
                                cls("source_support", span="table"), cls("target_support", span="counter")], text=text)
    if task_id:
        sheet["task_id"] = task_id
    return sheet


def run_place(tmp_path, bodies, *, sheet=None, capability=2, end=PLACE_END, name="ev", thresholds_=None, grip_contact=0.9,
              **kw):
    directory = write_evidence(tmp_path / name, bodies, frame_t=frames(end), **kw)
    if grip_contact is not None:  # the box meets a grip part at this time
        robot = next(b for b in bodies if b.collection == "actors")
        part = robot.parts[-1].part_id
        rows = [{"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1},
                {"type": "contact", "event": "begin", "t": grip_contact, "actor_a": "pick_box", "part_a": "body",
                 "actor_b": robot.id, "part_b": part}]
        (directory / "contacts.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    ctx = context(directory, role="gen0", constraint_sheet=sheet if sheet is not None else place_sheet(),
                  thresholds=thresholds_ or thresholds(), capability=capability)
    return run_layer(ctx)


def run_layer(ctx):
    result = ctx.new_result()
    X.evaluate(ctx, result)
    return result


def layer(result):
    return result["execution_layer"]


def failed(result):
    return [c["check_id"] for c in layer(result)["checks"] if c["passed"] is False]


def kinds(result):
    return [(e["kind"], e["t"]) for e in layer(result)["events"]]


def check(result, check_id, subject_start=""):
    found = [c for c in layer(result)["checks"] if c["check_id"] == check_id and c["subject"].startswith(subject_start)]
    assert len(found) == 1, [(c["check_id"], c["subject"]) for c in layer(result)["checks"]]
    return found[0]


# ---- bounce (c01) -----------------------------------------------------------------------------------------

BALL_R = 0.05


BALL_DT = 0.02


def bounce_trajectory(e, h=1.0, dt=0.001, until=3.0):
    """(centre height, vertical speed) of a ball dropped from a bottom height `h` at t = 0 that rebounds with restitution
    e, sampled every 0.02 s as a dict t -> (y, v); frozen until t = 0."""
    y, v, t = BALL_R + h, 0.0, 0.0
    samples = {}
    steps = int(round(until / dt))
    for i in range(steps + 1):
        if i % int(round(BALL_DT / dt)) == 0:
            samples[round(t, 10)] = (y, v)
        v -= G * dt
        y += v * dt
        if y <= BALL_R:
            y = BALL_R
            v = -e * v if abs(v) > 0.05 else 0.0
        t += dt
    return samples


def ball_scene(e=0.55, h=1.0, until=3.0, preroll_extra=0.0):
    samples = bounce_trajectory(e, h, until=until)

    def pos(row):
        t = row_t(row, BALL_DT)
        y = h + BALL_R + preroll_extra if t < 0 else samples[round(t, 10)][0]
        return (0.0, y, 0.0)

    def vel(row):
        t = row_t(row, BALL_DT)
        return (0.0, 0.0 if t < 0 else samples[round(t, 10)][1], 0.0)

    ball = BodySpec("pvc_ball_v1", [PartSpec("ball", "SphereCollider", {"radius_m": BALL_R}, pos, vel=vel, material="pvc")],
                    "actors", "dynamic_actor", 0.72)
    pipe = box("steel_pipe", (0.1, 0.12, 2.0), (0.0, 0.06, 2.0), role="static", mass=2.0, material="steel")
    return [ground(), ball, pipe]


def ball_sheet():
    bindings = {"ball": {"catalogue_classes": ["pvc_ball_v1"], "role": "dynamic"},
                "pad": {"catalogue_classes": ["ground"]}}
    return sheet_of(bindings, [cls("ball", span="PVC ball"), cls("pad", span="concrete pad")],
                    text="Drop the PVC ball from 1.0 m onto the concrete pad.")


def run_ball(tmp_path, *, e=0.55, h=1.0, until=3.0, partner="ground", declared=None, thresholds_=None, sheet=None,
             bodies=None, preroll_extra=0.0):
    bodies = bodies or ball_scene(e, h, until, preroll_extra)
    first = next(t for t, (y, v) in sorted(bounce_trajectory(e, h, until=until).items()) if t > 0 and v > 0)
    directory = write_evidence(tmp_path / "ball", bodies, frame_t=frames(until, BALL_DT), actor_kinds={"pvc_ball_v1": "ball"},
                               **({"material_pairs": declared} if declared is not None else {}))
    rows = [{"type": "header", "schema_version": "stage31-contacts/v1", "seed": 1}]
    if partner:
        rows.append({"type": "contact", "event": "begin", "t": first - 0.04, "actor_a": "pvc_ball_v1", "part_a": "ball",
                     "actor_b": partner, "part_b": "pad" if partner == "ground" else "pipe"})
    (directory / "contacts.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    ctx = context(directory, role="gen0", constraint_sheet=sheet or ball_sheet(), thresholds=thresholds_ or thresholds(),
                  capability=1)
    return run_layer(ctx)


# ---- hurdle (c03) -----------------------------------------------------------------------------------------

HURDLE_Z, HURDLE_DEPTH, HURDLE_TOP = 10.0, 0.3, 0.25
SPEED = 4.0


def humanoid_runner(foot_y, *, tilt=None, z_of_t=None, foot_dz=0.0, foot_len=0.28) -> BodySpec:
    """A pelvis capsule and torso box running along +z at SPEED m/s, and a foot box whose lowest point follows `foot_y(t)`
    (`foot_dz` ahead of the pelvis). `tilt(t)` degrees of torso lean about x. It stands still in the pre-roll (as the
    legacy runs do), so its telemetry row 0, where a route starts (PM R171), is its position at t = 0."""
    z = z_of_t or (lambda t: SPEED * max(t, 0.0))
    pelvis = PartSpec("pelvis", "CapsuleCollider", {"radius_m": 0.17, "height_m": 0.34, "axis": 1},
                      over_time(lambda t: (0.0, 0.875, z(t))), material="rubber")
    torso = PartSpec("torso", "BoxCollider", {"size_m": [0.34, 0.62, 0.2]},
                     over_time(lambda t: (0.0, 1.2, z(t))),
                     over_time(lambda t: tilt_q(tilt(t)) if tilt else (0.0, 0.0, 0.0, 1.0)), material="rubber")
    foot = PartSpec("foot_r", "BoxCollider", {"size_m": [0.19, 0.075, foot_len]},
                    over_time(lambda t: (0.1, foot_y(t) + 0.0375, z(t) + foot_dz)), material="rubber")
    return BodySpec("humanoid", [pelvis, torso, foot], "actors", "dynamic_actor", 25.0)


def hurdle_body() -> BodySpec:
    return BodySpec("hazard_0", [PartSpec("hurdle:hazard_0", "BoxCollider", {"size_m": [5.0, HURDLE_TOP, HURDLE_DEPTH]},
                                          (0.0, HURDLE_TOP / 2, HURDLE_Z), attributed=False, material="steel")],
                    "hazards", "hurdle", 0.0)


def hurdle_as_built():
    half = HURDLE_DEPTH / 2
    return {"goal_point": [0.0, 30.0], "route_mode": "straight_line",
            "hazards": [{"kind": "hurdle", "id": "hurdle:hazard_0", "bounds_min": [-2.5, 0.0, HURDLE_Z - half],
                         "bounds_max": [2.5, HURDLE_TOP, HURDLE_Z + half]}]}


def hurdle_sheet():
    bindings = {"robot": {"catalogue_classes": ["humanoid"], "role": "actor"},
                "hurdle": {"catalogue_classes": ["hurdle"]}}
    return sheet_of(bindings, [cls("robot", span="humanoid"), cls("hurdle", span="hurdle")])


def run_hurdle(tmp_path, humanoid, *, end=5.0, thresholds_=None, with_contact=False):
    bodies = [ground(), humanoid, hurdle_body()]
    directory = write_evidence(tmp_path / "hurdle", bodies, frame_t=frames(end), goal=HUMANOID_COMMAND,
                               as_built=hurdle_as_built(), actor_kinds={"humanoid": "humanoid"})
    ctx = context(directory, role="gen0", constraint_sheet=hurdle_sheet(), thresholds=thresholds_ or thresholds(),
                  capability=3)
    return run_layer(ctx)


# ---- water (c06, c07) ------------------------------------------------------------------------------------

PIT_X, PIT_Z = (-5.0, 5.0), (10.0, 20.0)
DECK_TOP = 0.0


def lake_ground():
    """Four slabs around the pit; top at y = 0."""
    return ground((((-15.0, -0.05, 0.0), (20.0, 0.1, 60.0)), ((15.0, -0.05, 0.0), (20.0, 0.1, 60.0)),
                   ((0.0, -0.05, -10.0), (10.0, 0.1, 40.0)), ((0.0, -0.05, 40.0), (10.0, 0.1, 40.0))))


def deck_body(top=DECK_TOP, width=3.0) -> BodySpec:
    return BodySpec("hazard_1", [PartSpec("bridge:hazard_1", "BoxCollider", {"size_m": [width, 0.1, 10.0]},
                                          (0.0, top - 0.05, 15.0), attributed=False, material="steel")],
                    "hazards", "bridge", 0.0)


def water_as_built(deck=None):
    hazards = [{"kind": "water", "id": "water:hazard_0", "depth_m": 6.0, "surface_y_m": 0.0,
                "polygon": [[PIT_X[0], PIT_Z[0]], [PIT_X[1], PIT_Z[0]], [PIT_X[1], PIT_Z[1]], [PIT_X[0], PIT_Z[1]]]}]
    if deck is not None:
        hazards.append({"kind": "bridge", "id": "bridge:hazard_1", "width_m": deck[0], "slope_deg": 0.0,
                        "deck_has_collider": True})
    return {"goal_point": [0.0, 30.0], "route_mode": "straight_line", "hazards": hazards}


def walker(link_y, *, name="humanoid", x=0.0, z_of_t=None, part="foot_r", ctype="BoxCollider", dims=None,
           tilt=None, rel_quat=(0.0, 0.0, 0.0, 1.0)) -> BodySpec:
    """A robot with one link (a foot box unless told) whose lowest point follows `link_y(t)`, walking along +z."""
    z = z_of_t or (lambda t: 5.0 + 2.0 * t)
    dims = dims or {"size_m": [0.19, 0.075, 0.28]}
    centre = 0.0375 if ctype == "BoxCollider" else 0.0
    link = PartSpec(part, ctype, dims, over_time(lambda t: (x, link_y(t) + centre, z(t))), material="rubber",
                    rel_quat=rel_quat)
    anchor = PartSpec("pelvis", "BoxCollider", {"size_m": [0.3, 0.3, 0.3]}, over_time(lambda t: (x, 1.5, z(t))),
                      material="rubber")
    parts = [anchor, link]
    if tilt is not None:  # a torso part whose lean (degrees about x) is tilt(t)
        parts.append(PartSpec("torso", "BoxCollider", {"size_m": [0.34, 0.62, 0.2]}, over_time(lambda t: (x, 1.9, z(t))),
                              over_time(lambda t: tilt_q(tilt(t))), material="rubber"))
    return BodySpec(name, parts, "actors", "dynamic_actor", 25.0)


def water_sheet(kind="humanoid"):
    bindings = {"robot": {"catalogue_classes": [kind], "role": "actor"},
                "water": {"catalogue_classes": ["water"], "hazard": True}}
    return sheet_of(bindings, [cls("robot", span="Jackal" if kind == "jackal" else kind), cls("water", span="lake")])


def run_water(tmp_path, robot, *, deck=None, deck_top=DECK_TOP, end=8.0, capability=6, thresholds_=None, kind="humanoid",
              sheet=None, no_water=False, name="water", ground_body=None):
    bodies = [ground_body or lake_ground(), robot, hazard_water()]
    if deck is not None:
        bodies.append(deck_body(deck_top, deck[0]))
    as_built = water_as_built(deck)
    if no_water:
        as_built = {"hazards": []}
    directory = write_evidence(tmp_path / name, bodies, frame_t=frames(end), goal=HUMANOID_COMMAND,
                               as_built=as_built, actor_kinds={robot.id: kind})
    ctx = context(directory, role="gen0", constraint_sheet=sheet or water_sheet(kind),
                  thresholds=thresholds_ or thresholds(), capability=capability)
    return run_layer(ctx)


def hazard_water() -> BodySpec:
    return BodySpec("hazard_0", [], "hazards", "water", 0.0)
