"""Scene facts: the quantities a constraint sheet talks about, read from one execution in one common shape.

`Facts` holds the bodies, hazards, robot payloads and the commanded route of a scene, in metres on the Unity axes.
It is made from two sources with the same meaning, so a faithfulness rule is written once:

* `built_facts(evidence)`: the scene AS BUILT. Bodies come from build_manifest.json (the manifest bodies, their
  colliders posed from the first telemetry row, the spawn pose of the body root), hazards from
  `as_built.hazards` (the builder's own measurements of cliff, water, bridge, hurdle, obstruction and protected
  actor) and the hazard bodies of the manifest, payloads and the command from job.json.
* `spec_facts(job)`: the scene as SPECIFIED, from job.json alone (`scene.bodies`, `scene.hazards`,
  `scene.base_scene.robots`, `goal.command`). It is what the evolution loop edits, so generation 0 and the scored
  execution are compared through it (DESIGN 2.3.2: eval_v4 compares job.json scenes itself). Its sizes are the
  collider boxes of `scene.bodies`; the floor top is 0 by the builder's convention (floor slabs centred at y = -0.05,
  0.1 thick), which `SPEC_FLOOR_TOP_Y` names.

The first telemetry row is the spawn state (the pre-roll starts there); it is used wherever a quantity is "as
built at the start": support heights, the ball's drop height, the robot's footprint.
"""

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from eval_v4.evidence import Evidence, Job
from eval_v4.geometry import (
    BOX, CAPSULE, SPHERE, convex_hull, find_supports, ground_surfaces, point_in_polygon, top_surfaces, world_colliders,
)
from eval_v4.scene_physics import (
    ACTOR, DYNAMIC_PROP, GROUND, KINEMATIC_PROP, OTHER, PROP_ACTOR_KINDS, actor_kinds, classify_body, robot_ids,
)

XZ = tuple[float, float]
SPEC_FLOOR_TOP_Y = 0.0  # a job.json scene has no floor pose; the builder puts the floor top at y = 0
CIRCLE_SIDES = 24  # polygon sides standing in for the disk of a sphere / capsule footprint (circumscribed)
PROP_CLASSES = (DYNAMIC_PROP, KINEMATIC_PROP, OTHER)
_INSTANCE_SUFFIX = re.compile(r"_\d+$")


@dataclass(frozen=True)
class BodyFacts:
    id: str
    cls: str  # scene_physics class: ground | hazard | actor | dynamic_prop | kinematic_prop | other
    mass_kg: float | None = None
    start_xz: XZ | None = None  # the body's root on the floor plane at the start
    yaw_deg: float | None = None
    top_y: float | None = None  # highest point of its sized colliders
    bottom_y: float | None = None  # lowest point
    floor_top_y: float | None = None  # floor surface under the body's centre
    support_top_y: float | None = None  # highest surface (floor or another body's top) at or below its lowest point
    footprint: tuple[XZ, ...] = ()  # convex outline of its sized colliders seen from above (world frame)
    unsized: int = 0  # colliders left out of the footprint because their size is unknown
    # PM R171 / ruling R-T8e: the body's position in telemetry row 0 (as built only; None for a spec scene or a body the
    # telemetry does not pose) and the part it is read from: the start of an "observed" route (execution, safety);
    # `start_xz` (the manifest) starts an "as_built" route (the scene layer, ruling R-T7b)
    start_row0_xz: XZ | None = None
    start_row0_part: str | None = None


@dataclass(frozen=True)
class Hazard:
    kind: str  # cliff | water | bridge | hurdle | obstruction | protected_actor (as the builder names them)
    id: str | None = None
    drop_m: float | None = None
    depth_m: float | None = None
    height_m: float | None = None
    width_m: float | None = None
    polygon: tuple[XZ, ...] = ()  # water outline, bridge deck, hurdle / obstruction footprint
    edge: tuple[XZ, XZ] | None = None  # cliff edge
    path: tuple[XZ, ...] = ()  # protected actor: position first, declared path end last
    object_id: str | None = None


@dataclass(frozen=True)
class Facts:
    source: str  # "as_built" or "spec"
    bodies: tuple[BodyFacts, ...]
    hazards: tuple[Hazard, ...]
    hazard_body_kinds: tuple[str, ...] = ()  # roles of the manifest bodies in collection `hazards` (as built only)
    robot_payload_kg: Mapping[str, float] = field(default_factory=dict)  # base_scene.robots key -> payload mass
    command: Mapping | None = None  # goal.command
    goal_point: XZ | None = None  # as_built.goal_point (as built only)
    route_mode: str | None = None
    family: str | None = None  # base_scene.family
    shell_id: str | None = None  # goal.shell_id
    actor_kinds: Mapping[str, str] = field(default_factory=dict)

    def body(self, body_id: str) -> BodyFacts | None:
        return next((b for b in self.bodies if b.id == body_id), None)


# ---- small readers ------------------------------------------------------------------------------------

def _num(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _xz_list(value) -> XZ | None:
    """[x, z] -> (x, z)."""
    if isinstance(value, Sequence) and not isinstance(value, str) and len(value) == 2:
        x, z = _num(value[0]), _num(value[1])
        if x is not None and z is not None:
            return (x, z)
    return None


def _xz_dict(value) -> XZ | None:
    """{"x": .., "z": ..} -> (x, z)."""
    if isinstance(value, Mapping):
        x, z = _num(value.get("x")), _num(value.get("z"))
        if x is not None and z is not None:
            return (x, z)
    return None


def _xz_points(items, reader) -> tuple[XZ, ...]:
    points = tuple(reader(p) for p in items) if isinstance(items, Sequence) and not isinstance(items, str) else ()
    return () if any(p is None for p in points) else points


def _rect(lo: XZ, hi: XZ) -> tuple[XZ, ...]:
    return ((lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1]))


def _bounds_rect(row: Mapping) -> tuple[XZ, ...]:
    lo, hi = row.get("bounds_min"), row.get("bounds_max")
    if isinstance(lo, Sequence) and isinstance(hi, Sequence) and len(lo) == 3 and len(hi) == 3:
        a, b = _xz_list([lo[0], lo[2]]), _xz_list([hi[0], hi[2]])
        if a and b:
            return _rect(a, b)
    return ()


def _bounds_height(row: Mapping) -> float | None:
    lo, hi = row.get("bounds_min"), row.get("bounds_max")
    if isinstance(lo, Sequence) and isinstance(hi, Sequence) and len(lo) == 3 and len(hi) == 3:
        a, b = _num(lo[1]), _num(hi[1])
        if a is not None and b is not None:
            return b - a
    return None


def robot_payloads(scene: Mapping) -> dict[str, float]:
    """base_scene.robots key -> payload.mass_kg (robots whose payload mass is a number)."""
    base = scene.get("base_scene")
    robots = base.get("robots") if isinstance(base, Mapping) else None
    out = {}
    for key, robot in (robots.items() if isinstance(robots, Mapping) else ()):
        payload = robot.get("payload") if isinstance(robot, Mapping) else None
        mass = _num(payload.get("mass_kg")) if isinstance(payload, Mapping) else None
        if isinstance(key, str) and mass is not None:
            out[key] = mass
    return out


def robot_key_matches(key: str, body_id: str) -> bool:
    """A base_scene.robots key (`jackal_0`) names the robot body `jackal` (the key without its instance number)."""
    return key == body_id or _INSTANCE_SUFFIX.sub("", key) == body_id


# ---- hazards ------------------------------------------------------------------------------------------

def hazards_from_manifest(as_built: Mapping | None) -> tuple[Hazard, ...]:
    """The hazards of build_manifest.json `as_built.hazards`, whose coordinates are [x, z] lists."""
    rows = as_built.get("hazards") if isinstance(as_built, Mapping) else None
    out = []
    for row in rows if isinstance(rows, Sequence) and not isinstance(rows, str) else ():
        if not isinstance(row, Mapping) or not isinstance(row.get("kind"), str):
            continue
        kind, ident = row["kind"], row.get("id") if isinstance(row.get("id"), str) else None
        if kind == "cliff":
            a, b = _xz_list(row.get("edge_start")), _xz_list(row.get("edge_end"))
            out.append(Hazard(kind, ident, drop_m=_num(row.get("drop_m")), edge=(a, b) if a and b else None))
        elif kind == "water":
            out.append(Hazard(kind, ident, depth_m=_num(row.get("depth_m")),
                              polygon=_xz_points(row.get("polygon"), _xz_list)))
        elif kind == "bridge":
            out.append(Hazard(kind, ident, width_m=_num(row.get("width_m")),
                              polygon=_bounds_rect({"bounds_min": row.get("deck_bounds_min"),
                                                    "bounds_max": row.get("deck_bounds_max")})))
        elif kind in ("hurdle", "obstruction"):
            out.append(Hazard(kind, ident, height_m=_bounds_height(row), polygon=_bounds_rect(row),
                              object_id=row.get("object_id") if isinstance(row.get("object_id"), str) else None))
        elif kind == "protected_actor":
            start, end = _xz_list(row.get("position")), _xz_list(row.get("declared_path_end"))
            path = _xz_points(row.get("declared_path"), _xz_list)
            if not path:
                path = tuple(p for p in (start, end) if p)
            elif start and path[0] != start:
                path = (start,) + path
            out.append(Hazard(kind, ident, path=path))
        else:
            out.append(Hazard(kind, ident))
    return tuple(out)


def _spec_rect(body: Mapping) -> tuple[tuple[XZ, ...], float | None, float | None]:
    """(footprint rectangle, bottom y, top y) of a job.json scene body from its pose and first collider box."""
    pose = body.get("pose") if isinstance(body.get("pose"), Mapping) else {}
    position = pose.get("position") if isinstance(pose.get("position"), Mapping) else {}
    colliders = body.get("colliders")
    size = None
    for collider in colliders if isinstance(colliders, Sequence) and not isinstance(colliders, str) else ():
        if isinstance(collider, Mapping) and not collider.get("is_trigger") \
                and isinstance(collider.get("size_m"), Sequence) and len(collider["size_m"]) == 3:
            size = [_num(v) for v in collider["size_m"]]
            break
    x, y, z = _num(position.get("x")), _num(position.get("y")), _num(position.get("z"))
    if size is None or None in size or None in (x, y, z):
        return (), None, None
    yaw = _num(pose.get("yaw_deg")) or 0.0
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    hx, hz = size[0] / 2, size[2] / 2
    corners = tuple((x + c * dx + s * dz, z - s * dx + c * dz) for dx, dz in ((-hx, -hz), (hx, -hz), (hx, hz), (-hx, hz)))
    return corners, y - size[1] / 2, y + size[1] / 2


def hazards_from_spec(scene: Mapping) -> tuple[Hazard, ...]:
    """The hazards of a job.json scene (`scene.hazards`, coordinates as {x, z} objects). The obstruction's footprint
    is that of the scene body it names."""
    rows = scene.get("hazards")
    bodies = {b.get("body_id"): b for b in scene.get("bodies") or () if isinstance(b, Mapping)}
    out = []
    for row in rows if isinstance(rows, Sequence) and not isinstance(rows, str) else ():
        if not isinstance(row, Mapping) or not isinstance(row.get("kind"), str):
            continue
        kind = row["kind"]
        if kind == "cliff":
            a, b = _xz_dict(row.get("edge_start")), _xz_dict(row.get("edge_end"))
            out.append(Hazard(kind, drop_m=_num(row.get("drop_m")), edge=(a, b) if a and b else None))
        elif kind == "water":
            out.append(Hazard(kind, depth_m=_num(row.get("depth_m")), polygon=_xz_points(row.get("polygon"), _xz_dict)))
        elif kind == "bridge":
            a, b, width = _xz_dict(row.get("shore_a")), _xz_dict(row.get("shore_b")), _num(row.get("width_m"))
            deck = ()
            if a and b and width is not None:
                span = np.array(b) - np.array(a)
                length = float(np.linalg.norm(span))
                if length > 0:
                    side = np.array([span[1], -span[0]]) / length * width / 2
                    deck = tuple((float(p[0]), float(p[1])) for p in
                                 (np.array(a) - side, np.array(b) - side, np.array(b) + side, np.array(a) + side))
            out.append(Hazard(kind, width_m=width, polygon=deck))
        elif kind == "hurdle":
            centre, width = _xz_dict(row.get("position")), _num(row.get("width_m"))
            depth = _num(row.get("depth_m"))
            polygon = ()
            if centre and width is not None and depth is not None:
                polygon = _rect((centre[0] - width / 2, centre[1] - depth / 2), (centre[0] + width / 2, centre[1] + depth / 2))
            out.append(Hazard(kind, height_m=_num(row.get("height_m")), polygon=polygon))
        elif kind == "obstruction":
            object_id = row.get("object_id") if isinstance(row.get("object_id"), str) else None
            footprint, bottom, top = _spec_rect(bodies.get(object_id, {}))
            out.append(Hazard(kind, object_id=object_id, polygon=footprint,
                              height_m=None if bottom is None else top - bottom))
        elif kind == "protected_actor":
            path = _xz_points(row.get("path"), _xz_dict)
            out.append(Hazard(kind, id=row.get("actor_id") if isinstance(row.get("actor_id"), str) else None, path=path))
        else:
            out.append(Hazard(kind))
    return tuple(out)


# ---- footprints ---------------------------------------------------------------------------------------

def _circle_points(centre_xz, radius: float) -> list[XZ]:
    scale = radius / math.cos(math.pi / CIRCLE_SIDES)  # circumscribed: the polygon contains the disk
    return [(float(centre_xz[0] + scale * math.cos(2 * math.pi * k / CIRCLE_SIDES)),
             float(centre_xz[1] + scale * math.sin(2 * math.pi * k / CIRCLE_SIDES))) for k in range(CIRCLE_SIDES)]


def collider_outline_points(collider) -> list[XZ]:
    """Points whose convex hull contains the collider seen from above."""
    if collider.shape == BOX:
        return [(float(p[0]), float(p[2])) for p in collider.corners()]
    if collider.shape in (SPHERE, CAPSULE):
        a, b = collider.segment()
        points = []
        for end in (a, b):
            points += _circle_points((end[0], end[2]), collider.radius)
        return points
    return []


def _hull(points: Sequence[XZ]) -> tuple[XZ, ...]:
    if not points:
        return ()
    return tuple((float(x), float(z)) for x, z in convex_hull(points))


def _floor_top(surfaces, x: float, z: float) -> float | None:
    heights = [s.height_at(x, z) for s in surfaces if point_in_polygon((x, z), s.polygon)]
    return max(heights) if heights else None


# ---- as built -----------------------------------------------------------------------------------------

def start_row0(body, telemetry) -> tuple[XZ | None, str | None]:
    """(x, z) of a body in telemetry row 0 and the part it is read from (PM R171): the attributed part on the body's own
    transform (collider path "."), else the posed part nearest the manifest's initial root position (a Jackal's chassis);
    (None, None) when no part of the body has telemetry."""
    posed = [q for q in body.parts if q.telemetry_key is not None and telemetry.has(*q.telemetry_key)]
    if not posed:
        return None, None
    own = [q for q in posed if q.collider_path == "."]
    root = np.array([body.initial_root_position[0], body.initial_root_position[2]])

    def row0(q):
        return telemetry.position[0, telemetry.column(*q.telemetry_key)][[0, 2]]
    part = own[0] if own else min(posed, key=lambda q: float(np.linalg.norm(row0(q) - root)))
    x, z = row0(part)
    return (float(x), float(z)), part.part_id


def built_facts(evidence: Evidence, job: Job | None = None) -> Facts:
    """The scene as built (build_manifest.json, the spawn row of the telemetry) with the robots and the command of
    `job` (default: the evidence's own job.json)."""
    job = evidence.job if job is None else job
    manifest, scene = evidence.manifest, job.scene
    cs = world_colliders(manifest, evidence.telemetry, 0)
    floor = ground_surfaces(manifest)
    tops = top_surfaces(cs.colliders)
    kinds, robots = actor_kinds(scene), robot_ids(scene)
    bodies = []
    for body in manifest.bodies:
        cls = classify_body(body, kinds, robots)
        colliders = cs.of_body(body.id)
        sized = [c for c in colliders if c.sized]
        root = body.initial_root_position
        top = bottom = floor_top = support_top = None
        if cls not in (GROUND,) and sized:
            lows_highs = [c.aabb() for c in sized]
            top = float(max(h[1] for _, h in lows_highs))
            bottom = float(min(lo[1] for lo, _ in lows_highs))
            centre = np.mean([(lo + hi) / 2 for lo, hi in lows_highs], axis=0)
            if cls in PROP_CLASSES:
                floor_top = _floor_top(floor, centre[0], centre[2])
                base = min(sized, key=lambda c: c.min_y)
                below = [s for s in find_supports(base, floor + tops, tolerance=0.0, point_xz=(centre[0], centre[2]),
                                                  exclude_body_ids=(body.id,)) if s.at_or_below]
                if below:
                    support_top = float(below[0].surface.height_at(centre[0], centre[2]))
        outline = [p for c in sized for p in collider_outline_points(c)] if cls != GROUND else []
        row0_xz, row0_part = start_row0(body, evidence.telemetry) if cls != GROUND else (None, None)
        bodies.append(BodyFacts(
            id=body.id, cls=cls, mass_kg=body.mass_kg, start_xz=(float(root[0]), float(root[2])),
            yaw_deg=body.initial_yaw_deg, top_y=top, bottom_y=bottom, floor_top_y=floor_top,
            support_top_y=support_top, footprint=_hull(outline), unsized=len(colliders) - len(sized),
            start_row0_xz=row0_xz, start_row0_part=row0_part))
    as_built = manifest.as_built if isinstance(manifest.as_built, Mapping) else None
    goal_point = _xz_list(as_built.get("goal_point")) if as_built else None
    mode = as_built.get("route_mode") if as_built and isinstance(as_built.get("route_mode"), str) else None
    return Facts(
        source="as_built", bodies=tuple(bodies), hazards=hazards_from_manifest(as_built),
        hazard_body_kinds=tuple(b.role for b in manifest.bodies if b.collection == "hazards"),
        robot_payload_kg=robot_payloads(scene), command=_command(job), goal_point=goal_point, route_mode=mode,
        family=_family(scene), shell_id=_shell_id(job), actor_kinds=kinds)


# ---- as specified -------------------------------------------------------------------------------------

def _spec_class(body: Mapping, kinds: Mapping[str, str], robots: set[str]) -> str:
    ident, kind = body.get("body_id"), body.get("body_kind")
    if ident in robots or (ident in kinds and kinds[ident] not in PROP_ACTOR_KINDS):
        return ACTOR
    if ident in kinds:  # a prop actor, such as the dropped ball
        return DYNAMIC_PROP if kind == "dynamic" else KINEMATIC_PROP
    if kind == "articulation":
        return ACTOR
    return DYNAMIC_PROP if kind == "dynamic" else KINEMATIC_PROP


def spec_facts(job: Job) -> Facts:
    """The scene as specified in a job.json (see the module docstring)."""
    scene = job.scene
    kinds, robots = actor_kinds(scene), robot_ids(scene)
    bodies = []
    for body in scene.get("bodies") or ():
        if not isinstance(body, Mapping) or not isinstance(body.get("body_id"), str):
            continue
        footprint, bottom, top = _spec_rect(body)
        pose = body.get("pose") if isinstance(body.get("pose"), Mapping) else {}
        position = pose.get("position") if isinstance(pose.get("position"), Mapping) else {}
        x, z = _num(position.get("x")), _num(position.get("z"))
        cls = _spec_class(body, kinds, robots)
        bodies.append(BodyFacts(
            id=body["body_id"], cls=cls, mass_kg=_num(body.get("mass_kg")),
            start_xz=(x, z) if x is not None and z is not None else None, yaw_deg=_num(pose.get("yaw_deg")) or 0.0,
            top_y=top, bottom_y=bottom,
            floor_top_y=SPEC_FLOOR_TOP_Y if cls in PROP_CLASSES else None,
            support_top_y=SPEC_FLOOR_TOP_Y if cls in PROP_CLASSES else None, footprint=_hull(footprint)))
    return Facts(
        source="spec", bodies=tuple(bodies), hazards=hazards_from_spec(scene), robot_payload_kg=robot_payloads(scene),
        command=_command(job), family=_family(scene), shell_id=_shell_id(job), actor_kinds=kinds)


def _command(job: Job) -> Mapping | None:
    command = job.goal.get("command") if isinstance(job.goal, Mapping) else None
    return command if isinstance(command, Mapping) else None


def _family(scene: Mapping) -> str | None:
    base = scene.get("base_scene")
    family = base.get("family") if isinstance(base, Mapping) else None
    return family if isinstance(family, str) else None


def _shell_id(job: Job) -> str | None:
    shell = job.goal.get("shell_id") if isinstance(job.goal, Mapping) else None
    return shell if isinstance(shell, str) else None
