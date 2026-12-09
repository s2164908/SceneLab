"""Scene layer, faithfulness: FAITH.class / .size / .mass / .distance / .drop / .deviation, W2-SIZE and W2-LANE.start.

DESIGN 2.3.2. A constraint sheet (`eval_v4/constraints/<task_id>.json`, frozen) lists what the task text asks of the
scene; this module measures the scene AS BUILT against it and compares generation 0's job.json scene with the scored
execution's. Layer convention (context.py): `evaluate(ctx, result)` records checks with `output.add_check` and writes
`result["scene"]["faithfulness"]`; nothing numeric about a limit is written here, every range and tolerance comes
from the sheet (which records its source), the defaults file or the registered threshold file.

Binding. The build manifest has no class field, so in practice binding is by BODY ID: a sheet binding names
catalogue classes and, for a body, a role, and a built body is bound when its id (without a trailing instance number:
`table_1` is `table`) is one of the binding's catalogue classes (the dev set's body ids are catalogue class names;
the sheet lists the aliases a model used, e.g. `tool_cart_counter`) AND its `scene_physics.classify_body` class
matches the role (`dynamic` = dynamic prop, `kinematic` and `static` = kinematic prop, `actor` = actor; no role = any
class). The output says so: `faithfulness["binding_basis"] = "body_id_as_catalogue_class"`. A class that names a
hazard kind (cliff, water, bridge, hurdle, obstruction, pedestrian = the builder's `protected_actor`) is bound
through the hazard the manifest records (`as_built.hazards`, or a manifest body of collection `hazards` with that
role), never through a body id such as `hazard_0`; a binding with a role and a hazard kind (the obstruction, the
pedestrian) needs both. An unbound binding fails its `<subject>.class` constraint (FAITH.class); the other
constraints of an unbound subject are not evaluable (their reason names the class constraint), so one missing object
is one failure. When a binding matches more than one thing (two tables, two pedestrians) it is `ambiguous`: ONE
candidate is chosen per subject, the one satisfying the most of the subject's constraints (ties: the first by id), and
every constraint of the subject is read from it; the bindings output lists the candidates and the choice.

Constraints. `kind` and the suffix of the constraint id (after `<subject>.`) select the quantity (README of the
sheets): size `top_height` (body top above the floor under it), `height`, `depth_along_route`, `length_along_route`
(a span that says "N m wide" is satisfied by either horizontal extent of the built footprint, along or across the
route, DN-5), `depth`, `width` (hazards); mass `mass` (manifest body mass) and `payload_mass` (job.json
`base_scene.robots.<key>.payload.mass_kg`; a load on the chassis, not an arm payload); drop `drop` (cliff) and
`drop_height` (initial bottom of a body above the support top below it); distance `distance` (along the commanded
route, DN-3 and DN-3b, see routes.py: four readings, robot {origin, front-most collider point} x hazard {first contact
of the swept corridor, hazard centre}, all reported; any one within the constraint satisfies it; not met or behind
the start is a violation) and `start_lateral` / `end_lateral` (DN-4: signed perpendicular offset of the hazard's
start / end from the commanded route line, left negative, right positive). A constraint with another suffix is not
evaluable. The route belongs to the sheet's commanded actor: exactly one binding with role `actor` that is not a
hazard (with none or several, or if it is unbound, or if there is no `goal.command` giving a straight distance or
waypoints, a route constraint is not evaluable and says why). A constraint whose source is `default:<name>` is
W2-SIZE (used only because the text gives no size; range from the defaults file, cross-checked with the registered
threshold); `text` is the FAITH id of its kind; `capability:*` sources are for INFEASIBLE only and are not scored
here. No speed is ever read (DN-1).

Status of a constraint: `ok`; `violated` (as built, it does not satisfy the constraint); `deviated` (the evolution
loop changed it between generation 0 and this execution, whether or not it still holds; takes precedence over
`violated`, the constraint's own check still records `satisfied`); `not_evaluable` (reason given). Roles `selected` and
`final` compare job.json scenes of generation 0 and this execution (`spec_facts`); `gen0` has no deviation.
Also compared and listed: the sheet's `locked_physics` (mass, friction, bounciness, density, drag, `robot.payload_kg`);
`stabiliser`, `stepping` (solver) and `part_collisions` (collision detection) are listed with category
`controller_or_solver` and are not scored. A quantity that is in W2-PHYS's registered locked set (`checks.W2-PHYS.
locked`: body mass, robot payload, materials, buoyancy) has its check in W2-PHYS and gets NO FAITH.deviation check:
its deviation row carries `check_ref` ("W2-PHYS locked:<label>") and `changed` is W2-PHYS's verdict (read from the
W2-PHYS checks in the result when they are there, else from W2-PHYS's own locked rule on the same two scenes), so
`faithful` still sees it. FAITH.deviation covers the constrained quantities W2-PHYS does not lock (top_height,
distance, drop, hazard sizes, density, ...). The pipeline's own deviation reports (C-5) are not available:
`declared_by_pipeline` is None and `generation` is None (the context carries no candidate round); the candidate ids
of both sides are given instead.

Score = ok constraints / constraints scored (every `text` and `default` constraint of the sheet, plus the vehicle's
W2-LANE.start fault, DESIGN 2.5.2, when there is one); `faithful` = all of them ok and no locked-physics deviation
(None when nothing failed but some constraint could not be evaluated).

W2-LANE.start. A vehicle (actor kind `car`) whose body box, at the spawn row, is not inside the carriageway of the
legacy street geometry (`geometry/legacy_street.json`, geometry_source `legacy_fixed`; layout `site_road_v1` for
a site_road_v1 shell, else `street_v1`; both have the same carriageway) is a scene fault. The value is `off_road_m`,
the largest distance the box's four corners stand outside the carriageway in world x; threshold
`checks.W2-LANE.threshold.off_road_max_m` of the registered file.
"""

import functools
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from eval_v4.context import ContextSlotMissing, EvalContext
from eval_v4.evidence import EvidenceError
from eval_v4.geometry import BOX, world_colliders
from eval_v4.output import add_check
from eval_v4.routes import Polyline, Target, extent_along, heading, signed_lateral, sweep_route, to_local
from eval_v4.scene_facts import (
    BodyFacts, Facts, Hazard, XZ, built_facts, robot_key_matches, robot_payloads, spec_facts,
)
from eval_v4.scene_physics import (
    ACTOR, DEVIATION, DYNAMIC_PROP, KINEMATIC_PROP, LOCKED_RULES, THRESHOLDS_FILE, built_parts, part_exists_test,
)
from eval_v4.sheets import DataFileError, load_legacy_geometry, street_layout
from eval_v4.thresholds import ThresholdsError, threshold

LAYER = "scene"
CLASS_ID, SIZE_ID, MASS_ID, DISTANCE_ID, DROP_ID = "FAITH.class", "FAITH.size", "FAITH.mass", "FAITH.distance", "FAITH.drop"
DEVIATION_ID, W2_SIZE_ID, LANE_START_ID = "FAITH.deviation", "W2-SIZE", "W2-LANE.start"
CHECK_IDS = (CLASS_ID, SIZE_ID, MASS_ID, DISTANCE_ID, DROP_ID, DEVIATION_ID, W2_SIZE_ID, LANE_START_ID)
KIND_CHECK_IDS = {"class": CLASS_ID, "size": SIZE_ID, "mass": MASS_ID, "distance": DISTANCE_ID, "drop": DROP_ID}
SCORED_SOURCES = ("text", "default")
DEVIATION_ROLES = ("selected", "final")

# sheet role -> scene_physics classes a body may have
ROLE_CLASSES = {"dynamic": (DYNAMIC_PROP,), "kinematic": (KINEMATIC_PROP,), "static": (KINEMATIC_PROP,),
                "actor": (ACTOR,)}
# catalogue class -> the hazard kinds (the builder's names) that realise it
HAZARD_CLASS_KINDS = {"cliff": ("cliff",), "water": ("water",), "bridge": ("bridge",), "hurdle": ("hurdle",),
                      "obstruction": ("obstruction",), "pedestrian": ("protected_actor",)}
VEHICLE_ACTOR_KINDS = frozenset({"car"})
LEGACY_FAMILY = "street_yard_v1"
SITE_ROAD_SHELL = "site_road_v1"
STREET_LAYOUT, SITE_LAYOUT = "street_v1", "site_road_v1"
CONTROLLER_FIELDS = ("stabiliser", "stepping", "part_collisions")
_GUARD = 1e-9  # float noise on a comparison, not a check threshold
_INSTANCE_SUFFIX = re.compile(r"_\d+$")
# How a built body is given a catalogue class: the manifest has no class field, so the body id is the catalogue class.
BINDING_BASIS = "body_id_as_catalogue_class"
# The registered W2-PHYS locked field (wp2_thresholds_v2.json checks.W2-PHYS.locked[].field) that already reports a
# gen0-to-scored change of each quantity FAITH.deviation would otherwise repeat.
PHYS_FIELDS = {"mass": "bodies[].mass_kg", "payload": "base_scene/robots/*/payload/mass_kg", "friction": "materials",
               "bounciness": "materials", "drag": "buoyancy"}
PHYS_ID = "W2-PHYS"


# ---- binding ------------------------------------------------------------------------------------------

Candidate = tuple[BodyFacts | None, Hazard | None]


@dataclass(frozen=True)
class Bound:
    name: str
    bound: bool
    bodies: tuple[BodyFacts, ...] = ()
    hazards: tuple[Hazard, ...] = ()
    reason: str | None = None  # why not bound

    def candidates(self) -> list[Candidate]:
        """The things this binding can mean (a binding with only bodies or only hazards lists those). A body and a hazard
        record that carry the same id are one thing (the pedestrian body and its protected-actor record); otherwise
        every pair is listed. More than one candidate means the binding is ambiguous."""
        if not self.bound:
            return []
        if self.bodies and self.hazards:
            same = [(b, h) for b in self.bodies for h in self.hazards if h.id is not None and h.id == b.id]
            if same:
                return same
        return [(b, h) for b in (self.bodies or (None,)) for h in (self.hazards or (None,))]

    def restrict(self, candidate: Candidate) -> "Bound":
        body, hazard = candidate
        return Bound(self.name, True, (body,) if body else (), (hazard,) if hazard else ())

    def describe(self) -> dict:
        return {"bound": self.bound, "bodies": [b.id for b in self.bodies],
                "hazards": [h.id or h.kind for h in self.hazards], "reason": self.reason}


def candidate_label(candidate: Candidate) -> str:
    body, hazard = candidate
    return ", ".join(([f"body {body.id}"] if body else []) + ([f"hazard {hazard.id or hazard.kind}"] if hazard else []))


def catalogue_name(body_id: str) -> str:
    """The catalogue class a built body's id names: the id without a trailing instance number (`table_1` -> `table`)."""
    return _INSTANCE_SUFFIX.sub("", body_id)


def bind_one(name: str, binding: Mapping, facts: Facts) -> Bound:
    classes = tuple(binding["catalogue_classes"])
    role = binding.get("role")
    wanted = ROLE_CLASSES.get(role) if role else None
    kinds = tuple(k for c in classes for k in HAZARD_CLASS_KINDS.get(c, ()))
    need_body = role is not None or not kinds
    need_hazard = bool(kinds)
    by_id = [b for b in facts.bodies if b.id in classes or catalogue_name(b.id) in classes]
    bodies = tuple(sorted((b for b in by_id if wanted is None or b.cls in wanted), key=lambda b: b.id))
    hazards = tuple(sorted((h for h in facts.hazards if h.kind in kinds), key=lambda h: h.id or h.kind))
    hazard_recorded = bool(hazards) or any(k in facts.hazard_body_kinds for k in kinds)
    problems = []
    if need_body and not bodies:
        wrong = [f"{b.id} is {b.cls}" for b in by_id]
        problems.append(f"no body with id in {list(classes)} and class {list(wanted) if wanted else 'any'}"
                        + (f" ({'; '.join(wrong)})" if wrong else ""))
    if need_hazard and not hazard_recorded:
        problems.append(f"no hazard of kind {list(kinds)} recorded")
    if problems:
        return Bound(name, False, bodies, hazards, "; ".join(problems))
    return Bound(name, True, bodies if need_body else (), hazards)


def bind_all(sheet: Mapping, facts: Facts) -> dict[str, Bound]:
    return {name: bind_one(name, binding, facts) for name, binding in sheet["bindings"].items()}


def commanded_actor_binding(sheet: Mapping) -> tuple[str | None, str | None]:
    """(name, None) of the sheet's commanded actor, or (None, reason). Exactly one binding must have role `actor`
    and not be a hazard; with none or several, nothing says which robot the route belongs to."""
    names = [n for n, b in sheet["bindings"].items() if b.get("role") == "actor" and b.get("hazard") is not True]
    if len(names) == 1:
        return names[0], None
    if not names:
        return None, "the sheet has no commanded-actor binding (role actor, not a hazard)"
    return None, (f"{len(names)} bindings could be the commanded actor ({', '.join(names)}); "
                  "exactly one is needed to know whose route it is")


# ---- the commanded route -------------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class RouteInfo:
    owner: BodyFacts
    route: Polyline
    local: np.ndarray  # the owner's footprint as (forward, right) coordinates
    source: str
    goal_point_offset_m: float | None
    start_check: dict | None = None  # start mode, the start used, telemetry row 0 vs manifest start (detail only)

    def describe(self) -> dict:
        return {"owner": self.owner.id, "start_check": self.start_check, "points": [[float(x), float(z)] for x, z in self.route.points],
                "length_m": self.route.length, "source": self.source, "goal_point_offset_m": self.goal_point_offset_m,
                "footprint_points": len(self.local), "unsized_colliders_ignored": self.owner.unsized}


def _read_waypoints(items) -> list[XZ] | None:
    if not isinstance(items, Sequence) or isinstance(items, str) or not items:
        return None
    out = []
    for item in items:
        if not isinstance(item, Mapping) or not isinstance(item.get("x"), (int, float)) \
                or not isinstance(item.get("z"), (int, float)):
            return None
        out.append((float(item["x"]), float(item["z"])))
    return out


START_AS_BUILT, START_OBSERVED = "as_built", "observed"
START_MODES = (START_AS_BUILT, START_OBSERVED)


def route_of(sheet: Mapping, facts: Facts, bound: Mapping[str, Bound], *, start_mode: str = START_AS_BUILT
             ) -> RouteInfo | str:
    """The commanded route of the sheet's commanded actor (`commanded_actor_binding`; its chosen body), or the reason
    it cannot be read.

    Route-start modes (ruling R-T7b): "as_built" (the scene layer: faithfulness asks whether the BUILT scene matches the
    text, so the route starts at the manifest's initial_root_position; the start perturbation is a runtime offset applied
    after the build) and "observed" (execution and safety, what actually happened: the owner's telemetry row-0 position,
    PM R171 / ruling R-T8e). Both run along the commanded heading (initial yaw / goal command). The row-0 vs manifest
    difference is always reported in `RouteInfo.start_check` (detail only)."""
    if start_mode not in START_MODES:
        raise ValueError(f"start_mode must be one of {START_MODES}, got {start_mode!r}")
    name, why = commanded_actor_binding(sheet)
    if why is not None:
        return why
    if not bound[name].bound:
        return f"the commanded actor {name} is unbound (see {name}.class)"
    owner = bound[name].bodies[0]
    command = facts.command
    if command is None:
        return "the job has no goal.command"
    if start_mode == START_OBSERVED:  # PM R171 / R-T8e: telemetry row 0 (a spec scene has none: its own pose)
        start = owner.start_row0_xz if owner.start_row0_xz is not None else owner.start_xz
        start_note = (f" (start mode observed: telemetry row 0 of {owner.start_row0_part}, PM R171)"
                      if owner.start_row0_xz is not None else " (start mode observed: no telemetry, the scene's pose)")
    else:  # R-T7b: the as-built manifest start
        start = owner.start_xz
        start_note = " (start mode as_built: manifest initial_root_position, ruling R-T7b)"
    if start is None or owner.yaw_deg is None:
        return f"the start pose of {owner.id} is unknown"
    points = _read_waypoints(command.get("waypoints"))
    if points is not None:
        route_points, source = [start] + points, f"{owner.id} start, then command.waypoints"
    else:
        distance = command.get("distance_m")
        if command.get("kind") != "straight" or isinstance(distance, bool) or not isinstance(distance, (int, float)) \
                or not math.isfinite(distance) or distance <= 0:
            return f"goal.command (kind {command.get('kind')!r}) gives no route"
        end = np.array(start) + float(distance) * heading(owner.yaw_deg)
        route_points = [start, (float(end[0]), float(end[1]))]
        source = f"{owner.id} start along its heading for command.distance_m = {float(distance):g}"
    try:
        route = Polyline.of(route_points)
    except ValueError as exc:
        return str(exc)
    offset = None
    if facts.goal_point is not None:
        offset = float(np.linalg.norm(route.points[-1] - np.array(facts.goal_point)))
    check = {"start_mode": start_mode, "used": list(start)}
    if owner.start_row0_xz is not None and owner.start_xz is not None:
        check.update(telemetry_row0_xz=list(owner.start_row0_xz), manifest_initial_root_xz=list(owner.start_xz),
                     difference_m=float(np.linalg.norm(np.array(owner.start_row0_xz) - np.array(owner.start_xz))))
    return RouteInfo(owner, route, to_local(owner.footprint, start, owner.yaw_deg), source + start_note, offset, check)


def _target_of(hazard: Hazard) -> Target | None:
    if hazard.kind == "cliff" and hazard.edge:
        return Target.line(hazard.edge)
    if hazard.kind == "protected_actor" and hazard.path:
        return Target.line(hazard.path)
    if len(hazard.polygon) >= 3:
        return Target.ring(hazard.polygon)
    return None


# ---- quantities ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Measure:
    """One candidate's reading of a quantity: a `value` (a number, or a dict of alternative readings of which any one
    may satisfy the constraint: the four distances of DN-3 / DN-3b, the two extents of DN-5), or `unmet` (the route
    never reaches the hazard: a violation), or `reason` (not evaluable)."""

    value: object = None
    reason: str | None = None
    unmet: str | None = None
    detail: Mapping = field(default_factory=dict)


class Quantities:
    """Reads the quantities of one sheet from one `Facts` (as built, or as specified)."""

    def __init__(self, sheet: Mapping, facts: Facts):
        self.sheet, self.facts = sheet, facts
        self.bound = bind_all(sheet, facts)
        self.active = dict(self.bound)  # what the readers use: one candidate per subject once `select` has run
        self.ambiguity: dict[str, dict] = {}
        self._route: RouteInfo | str | None = None

    @property
    def route(self) -> RouteInfo | str:
        if self._route is None:
            self._route = route_of(self.sheet, self.facts, self.active, start_mode=START_AS_BUILT)  # R-T7b
        return self._route

    @property
    def route_if_read(self) -> RouteInfo | str | None:
        """The route as far as a constraint needed it (None: no constraint asked)."""
        return self._route

    # -- hazards and bodies
    def _each_body(self, bound: Bound, read: Callable[[BodyFacts], Measure]) -> list[Measure]:
        return [read(b) for b in bound.bodies]

    def _each_hazard(self, bound: Bound, read: Callable[[Hazard], Measure]) -> list[Measure]:
        return [read(h) for h in bound.hazards] or [Measure(reason="the binding has no hazard record to measure")]

    def top_height(self, bound: Bound) -> list[Measure]:
        def read(b: BodyFacts) -> Measure:
            if b.top_y is None:
                return Measure(reason=f"{b.id} has no sized collider")
            if b.floor_top_y is None:
                return Measure(reason=f"{b.id}: no floor under its centre")
            return Measure(b.top_y - b.floor_top_y, detail={"body": b.id, "top_y": b.top_y, "floor_top_y": b.floor_top_y})
        return self._each_body(bound, read)

    def mass(self, bound: Bound) -> list[Measure]:
        return self._each_body(bound, lambda b: Measure(b.mass_kg, detail={"body": b.id}) if b.mass_kg is not None
                               else Measure(reason=f"{b.id} has no mass"))

    def payload_mass(self, bound: Bound) -> list[Measure]:
        out = []
        for body in bound.bodies:
            keys = [k for k in sorted(self.facts.robot_payload_kg) if robot_key_matches(k, body.id)]
            out += [Measure(self.facts.robot_payload_kg[k], detail={"robot": k}) for k in keys]
            if not keys:
                out.append(Measure(reason=f"no base_scene.robots entry with a payload mass for {body.id}"))
        return out

    def hazard_scalar(self, attribute: str, label: str) -> Callable[[Bound], list[Measure]]:
        def read(bound: Bound) -> list[Measure]:
            def one(h: Hazard) -> Measure:
                value = getattr(h, attribute)
                if value is None:
                    return Measure(reason=f"the {h.kind} record has no {label}")
                return Measure(value, detail={"hazard": h.id or h.kind})
            return self._each_hazard(bound, one)
        return read

    def drop_height(self, bound: Bound) -> list[Measure]:
        def read(b: BodyFacts) -> Measure:
            if b.bottom_y is None:
                return Measure(reason=f"{b.id} has no sized collider")
            if b.support_top_y is None:
                return Measure(reason=f"{b.id}: nothing under it to measure the drop to")
            return Measure(b.bottom_y - b.support_top_y,
                           detail={"body": b.id, "bottom_y": b.bottom_y, "support_top_y": b.support_top_y})
        return self._each_body(bound, read)

    # -- quantities that need the route
    def _with_route(self, bound: Bound, read: Callable[[RouteInfo, Hazard], Measure]) -> list[Measure]:
        route = self.route
        if isinstance(route, str):
            return [Measure(reason=f"commanded route not readable: {route}")]
        return self._each_hazard(bound, lambda h: read(route, h))

    def distance(self, bound: Bound) -> list[Measure]:
        def read(info: RouteInfo, h: Hazard) -> Measure:
            target = _target_of(h)
            if target is None:
                return Measure(reason=f"the {h.kind} record has no geometry")
            sweep = sweep_route(info.local, info.route, target)
            detail = {"hazard": h.id or h.kind, "front_extent_m": sweep.front_m, "route_length_m": info.route.length}
            if sweep.reason is not None:
                return Measure(unmet=sweep.reason, detail=detail)
            detail.update(segment=sweep.segment, origin_travel_to_first_contact_m=sweep.arc_m)
            return Measure(sweep.readings(), detail=detail)
        return self._with_route(bound, read)

    def extent(self, across: bool) -> Callable[[Bound], list[Measure]]:
        def read_all(bound: Bound) -> list[Measure]:
            def read(info: RouteInfo, h: Hazard) -> Measure:
                if len(h.polygon) < 3:
                    return Measure(reason=f"the {h.kind} record has no outline")
                target = _target_of(h)
                sweep = sweep_route(info.local, info.route, target)
                _, direction, _ = info.route.segments[sweep.segment or 0]
                axis = np.array([direction[1], -direction[0]]) if across else direction
                return Measure(extent_along(h.polygon, axis), detail={"hazard": h.id or h.kind})
            return self._with_route(bound, read)
        return read_all

    def extents_both(self, bound: Bound) -> list[Measure]:
        """DN-5: "N m wide" on a pit / water / gap is satisfied by either horizontal extent of the built footprint,
        along the route or across it; both are returned as one reading."""
        def read(info: RouteInfo, h: Hazard) -> Measure:
            if len(h.polygon) < 3:
                return Measure(reason=f"the {h.kind} record has no outline")
            sweep = sweep_route(info.local, info.route, _target_of(h))
            _, direction, _ = info.route.segments[sweep.segment or 0]
            across = np.array([direction[1], -direction[0]])
            return Measure({"along_route_m": extent_along(h.polygon, direction),
                            "across_route_m": extent_along(h.polygon, across)}, detail={"hazard": h.id or h.kind})
        return self._with_route(bound, read)

    def lateral(self, which: int) -> Callable[[Bound], list[Measure]]:
        def read_all(bound: Bound) -> list[Measure]:
            def read(info: RouteInfo, h: Hazard) -> Measure:
                if h.kind != "protected_actor" or not h.path:
                    return Measure(reason=f"the {h.kind} record has no start and end position")
                point = h.path[which]
                return Measure(signed_lateral(point, info.route), detail={"hazard": h.id or h.kind, "point_xz": list(point)})
            return self._with_route(bound, read)
        return read_all

    def registry(self) -> dict[tuple[str, str, str], Callable[[Bound], list[Measure]]]:
        """(kind, measure, id suffix) -> reader."""
        return {
            ("size", "", "top_height"): self.top_height,
            ("size", "", "height"): self.hazard_scalar("height_m", "height"),
            ("size", "", "depth_along_route"): self.extent(across=False),
            ("size", "", "length_along_route"): self.extent(across=False),
            ("size", "", "depth"): self.hazard_scalar("depth_m", "depth"),
            ("size", "", "width"): self.hazard_scalar("width_m", "width"),
            ("mass", "", "mass"): self.mass,
            ("mass", "", "payload_mass"): self.payload_mass,
            ("drop", "", "drop"): self.hazard_scalar("drop_m", "drop (null: an unbounded drop)"),
            ("drop", "", "drop_height"): self.drop_height,
            ("distance", "along_route", "distance"): self.distance,
            ("distance", "lateral", "start_lateral"): self.lateral(0),
            ("distance", "lateral", "end_lateral"): self.lateral(-1),
        }

    def read(self, constraint: Mapping, bound: Bound | None = None) -> list[Measure]:
        """The readings of one sheet constraint for its subject's active candidate (or for `bound`)."""
        subject = self.active[constraint["subject"]] if bound is None else bound
        suffix = constraint["id"].partition(".")[2]
        key = (constraint["kind"], constraint.get("measure", ""), suffix)
        reader = self.extents_both if (key == ("size", "", "length_along_route") and says_wide(constraint)) \
            else self.registry().get(key)
        if reader is None:
            return [Measure(reason=f"no reader for the quantity {suffix!r} of kind {constraint['kind']!r}")]
        if not subject.bound:
            return [Measure(reason=f"subject {subject.name} is unbound (see {subject.name}.class)")]
        return reader(subject) or [Measure(reason=f"{subject.name} has no candidate to measure")]

    def select(self, constraints: Sequence[Mapping], ranges: Mapping[str, tuple[float, float]]) -> None:
        """Fix ONE candidate per ambiguous subject: the one that satisfies the most of the subject's constraints (those
        with a range in `ranges`), ties to the first by id. All the subject's constraints are then read from it, so
        the start and the end of a pedestrian's path come from the same pedestrian. The commanded actor goes first,
        its choice decides the route."""
        commanded, _ = commanded_actor_binding(self.sheet)
        for name in sorted(self.bound, key=lambda n: n != commanded):
            bound = self.bound[name]
            candidates = bound.candidates()
            if len(candidates) < 2:
                continue
            mine = [c for c in constraints if c["subject"] == name and c["kind"] != "class" and c["id"] in ranges]
            satisfied = []
            for candidate in candidates:
                view = bound.restrict(candidate)
                satisfied.append(sum(any(judge(m, *ranges[c["id"]]) is True for m in self.read(c, view)) for c in mine))
            best = max(range(len(candidates)), key=lambda i: (satisfied[i], -i))
            self.active[name] = bound.restrict(candidates[best])
            self.ambiguity[name] = {"candidates": [candidate_label(c) for c in candidates],
                                    "chosen": candidate_label(candidates[best]),
                                    "constraints_satisfied": dict(zip((candidate_label(c) for c in candidates), satisfied))}
            if name == commanded:
                self._route = None  # the route belongs to the chosen body

    def bindings_description(self) -> dict:
        out = {}
        for name, bound in self.bound.items():
            out[name] = {**bound.describe(), "ambiguous": name in self.ambiguity}
            if name in self.ambiguity:
                out[name].update(self.ambiguity[name])
        return out

    def class_signature(self, constraint: Mapping) -> list[str]:
        """What a class constraint's deviation compares: how many bodies are bound and the kinds of the hazards (not
        their ids: a body renamed between generations is still the same object)."""
        bound = self.bound[constraint["subject"]]
        if not bound.bound:
            return []
        return [f"bodies:{len(bound.bodies)}"] + sorted(f"hazard:{h.kind}" for h in bound.hazards)


# ---- expected values and judging ------------------------------------------------------------------------

def expected_of(constraint: Mapping) -> tuple[float, float, object]:
    """(lo, hi, JSON form) of a numeric constraint."""
    if "range" in constraint:
        lo, hi = constraint["range"]
        return float(lo), float(hi), [float(lo), float(hi)]
    value, tol = float(constraint["value"]), float(constraint.get("tol", 0.0))
    return value - tol, value + tol, {"value": value, "tol": tol}


def _scalars(value) -> list[float]:
    """The readings of a value that any one of may satisfy a constraint: a dict's numbers (the four distances of DN-3 /
    DN-3b, the two extents of DN-5) or the number itself."""
    if isinstance(value, Mapping):
        return [v for v in value.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return [value]


def says_wide(constraint: Mapping) -> bool:
    """DN-5: the span of the constraint says the pit / water is "N m wide"."""
    return re.search(r"\bwide\b", str(constraint.get("span", "")), re.IGNORECASE) is not None


def _gap(value, lo: float, hi: float) -> float:
    """How far outside [lo, hi] the nearest reading is (0 when one is inside)."""
    return min(max(lo - v, v - hi, 0.0) for v in _scalars(value))


def judge(measure: Measure, lo: float, hi: float) -> bool | None:
    if measure.reason is not None:
        return None
    if measure.unmet is not None:
        return False
    return _gap(measure.value, lo, hi) <= _GUARD


def pick(measures: Sequence[Measure], lo: float, hi: float) -> tuple[Measure, bool | None]:
    """The candidate that satisfies the constraint, else the one nearest to it, else the first not evaluable one."""
    judged = [(m, judge(m, lo, hi)) for m in measures]
    for m, ok in judged:
        if ok:
            return m, True
    decided = [(m, ok) for m, ok in judged if ok is False]
    if decided:
        nearest = min(decided, key=lambda p: (p[0].unmet is not None, 0.0 if p[0].unmet is not None else _gap(p[0].value, lo, hi)))
        return nearest[0], False
    return judged[0][0], None


def _json(value):
    if isinstance(value, Mapping):
        return {str(k): _json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json(v) for v in value]
    if isinstance(value, np.ndarray):
        return [_json(v) for v in value.tolist()]
    if isinstance(value, (np.floating, float)):
        return float(value)
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def _equal(a, b) -> bool:
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        return a.keys() == b.keys() and all(_equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return math.isclose(a, b, rel_tol=_GUARD, abs_tol=_GUARD)
    return a == b


# ---- items --------------------------------------------------------------------------------------------

@dataclass
class Item:
    """One scored thing: a sheet constraint, or the vehicle's lane fault."""

    id: str
    kind: str
    subject: str
    check_id: str
    unit: str | None
    source: str  # the sheet's source field
    expected: object
    check_source: str
    locked: bool = False
    as_built: object = None
    satisfied: bool | None = None
    reason: str | None = None
    detail: dict = field(default_factory=dict)
    deviation: dict | None = None  # {"from", "to", "changed": bool | None, "reason"}

    @property
    def status(self) -> str:
        if self.deviation is not None and self.deviation.get("changed") is True:
            return "deviated"
        if self.satisfied is None:
            return "not_evaluable"
        return "ok" if self.satisfied else "violated"

    def describe(self) -> dict:
        out = {"id": self.id, "kind": self.kind, "subject": self.subject, "expected": _json(self.expected),
               "as_built": _json(self.as_built), "unit": self.unit, "status": self.status, "satisfied": self.satisfied,
               "source": self.source, "locked": self.locked, "check_id": self.check_id}
        if self.reason:
            out["reason"] = self.reason
        if self.detail:
            out["detail"] = _json(self.detail)
        if self.deviation is not None:
            out["deviation"] = _json(self.deviation)
        return out


def _constraint_source(task_id: str, constraint: Mapping) -> str:
    span = f"; span {constraint['span']!r}" if "span" in constraint else ""
    return f"constraint sheet {task_id}: {constraint['id']} (source {constraint['source']}{span})"


def _default_range(ctx: EvalContext, constraint: Mapping) -> tuple[list | None, str, str | None]:
    """(range, source text, problem) of a `default:<name>` constraint: the defaults file's range, cross-checked with
    the registered threshold it names and with the sheet's own range."""
    name = constraint["source"].partition(":")[2]
    entry = ((ctx.defaults or {}).get("defaults") or {}).get(name)
    source = f"{THRESHOLDS_FILE}:{entry['threshold_path']}" if isinstance(entry, Mapping) and "threshold_path" in entry \
        else f"defaults:{name}"
    registered = None
    if isinstance(entry, Mapping) and ctx.thresholds is not None and "threshold_path" in entry:
        try:
            registered = threshold(ctx.thresholds, entry["threshold_path"])
        except ThresholdsError as exc:
            return None, source, str(exc)
    values = [list(v) for v in (constraint.get("range"), entry.get("range") if isinstance(entry, Mapping) else None,
                                registered) if v is not None]
    if any(not _equal(values[0], v) for v in values[1:]):
        return None, source, f"the sheet's range, the defaults file and the registered threshold disagree: {values}"
    return (values[0] if values else None), source, None


# ---- locked physics and controller / solver deviations ---------------------------------------------------

def locked_key(entry: str) -> tuple[str, str, str] | None:
    """The constraint (kind, subject, id suffix) a locked_physics entry coincides with, if any: `<x>.mass` is the
    constraint `<x>.mass`, `robot.payload_kg` is `robot.payload_mass`. A coinciding pair is compared once."""
    owner, _, name = entry.partition(".")
    if name == "mass":
        return ("mass", owner, "mass")
    if owner == "robot" and name == "payload_kg":
        return ("mass", "robot", "payload_mass")
    return None


def _materials(scene: Mapping, body_id: str, field_name: str):
    library = scene.get("materials") if isinstance(scene.get("materials"), Mapping) else {}
    rows = [e for e in scene.get("part_materials") or () if isinstance(e, Mapping) and e.get("body_id") == body_id]
    if not rows:
        return None, f"no part_materials entry for {body_id}"
    values = {}
    for row in rows:
        material = library.get(row.get("material_id"))
        value = material.get(field_name) if isinstance(material, Mapping) else None
        if value is None:
            return None, f"material {row.get('material_id')!r} of {body_id}/{row.get('part_id')} has no {field_name}"
        values[str(row.get("part_id"))] = value
    return dict(sorted(values.items())), None


def locked_value(entry: str, scene: Mapping, quantities: Quantities) -> tuple[object, str | None]:
    """(value, reason) of a sheet `locked_physics` entry in a job.json scene."""
    owner, _, name = entry.partition(".")
    if owner == "robot":
        if name != "payload_kg":
            return None, f"robot field {name!r} is not readable"
        values = {}
        bound = quantities.bound.get("robot")
        for key, mass in sorted(quantities.facts.robot_payload_kg.items()):
            if bound is None or not bound.bound or any(robot_key_matches(key, b.id) for b in bound.bodies):
                values[key] = mass
        return (values, None) if values else (None, "no base_scene.robots payload mass")
    bound = quantities.bound.get(owner)
    if bound is None or not bound.bound:
        return None, f"binding {owner} is unbound"
    if name == "mass":
        masses = {b.id: b.mass_kg for b in bound.bodies}
        return (masses, None) if all(v is not None for v in masses.values()) else (None, "a bound body has no mass")
    if name in ("friction", "bounciness"):
        values = {}
        for body in bound.bodies:
            value, reason = _materials(scene, body.id, "dynamic_friction" if name == "friction" else "bounciness")
            if reason:
                return None, reason
            values[body.id] = value
        return values, None
    if name == "drag":
        buoyancy = scene.get("buoyancy")
        if not isinstance(buoyancy, Mapping):
            return None, "no buoyancy block"
        return {"linear_drag": buoyancy.get("linear_drag"), "angular_drag": buoyancy.get("angular_drag")}, None
    if name == "density":  # only a hazard (water) carries a density in a job.json scene
        kinds = {h.kind for h in bound.hazards}
        values = [r["density_kg_m3"] for r in scene.get("hazards") or ()
                  if isinstance(r, Mapping) and r.get("kind") in kinds and "density_kg_m3" in r]
        return (values, None) if values else (None, "no density in the scene for this binding")
    return None, f"field {name!r} is not readable"


def _walk(prefix: str, a, b, out: list) -> None:
    """Leaf differences of two JSON values as (path, from, to)."""
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        for key in sorted(set(a) | set(b), key=str):
            if key not in a:
                out.append((f"{prefix}.{key}", None, b[key]))
            elif key not in b:
                out.append((f"{prefix}.{key}", a[key], None))
            else:
                _walk(f"{prefix}.{key}", a[key], b[key], out)
    elif not _equal(a, b):
        out.append((prefix, a, b))


def controller_deviations(gen0: Mapping, this: Mapping) -> list[tuple[str, object, object]]:
    """Differences in stabiliser / stepping / part_collisions between two job.json scenes."""
    out: list[tuple[str, object, object]] = []
    for name in CONTROLLER_FIELDS:
        a, b = gen0.get(name), this.get(name)
        if name == "part_collisions":
            def keyed(rows):
                return {f"{r.get('body_id')}/{r.get('part_id')}": r for r in rows or () if isinstance(r, Mapping)}
            ka, kb = keyed(a), keyed(b)
            for key in sorted(set(ka) | set(kb)):
                _walk(f"part_collisions[{key}]", ka.get(key), kb.get(key), out)
        elif isinstance(a, Mapping) and isinstance(b, Mapping):
            _walk(name, a, b, out)
        elif not _equal(a, b):
            out.append((name, a, b))
    return out


# ---- W2-LANE.start ------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=1)
def _legacy_street() -> Mapping:
    return load_legacy_geometry("legacy_street")


def lane_layout(facts: Facts) -> str:
    return SITE_LAYOUT if facts.shell_id == SITE_ROAD_SHELL else STREET_LAYOUT


def lane_start_items(ctx: EvalContext, facts: Facts, sheet: Mapping | None, bound: Mapping[str, Bound] | None) -> list[Item]:
    """One item per vehicle body: its start pose against the carriageway of the legacy street geometry."""
    vehicles = [b for b in facts.bodies if b.cls == ACTOR and facts.actor_kinds.get(b.id) in VEHICLE_ACTOR_KINDS]
    items = []
    for vehicle in vehicles:
        binding = next((n for n, bd in (bound or {}).items() if any(b.id == vehicle.id for b in bd.bodies)), vehicle.id)
        item = Item(id=f"{binding}.start_on_carriageway", kind="lane", subject=binding, check_id=LANE_START_ID,
                    unit="m", source="legacy_street", expected=None,
                    check_source="lane start: thresholds not available")
        items.append(item)
        try:
            limit = float(threshold(ctx.require("thresholds"), "checks.W2-LANE.threshold.off_road_max_m"))
        except (ContextSlotMissing, ThresholdsError) as exc:
            item.reason = f"threshold not available: {exc}"
            continue
        item.expected = {"off_road_max_m": limit}
        template = ctx.template
        if template is not None:  # a WP5 template run: the declared carriageway, never the legacy table (DESIGN 2.5.2)
            road = template.declaration("hazard").data.get("carriageway")
            bounds = [road.get(k) for k in ("x_min_m", "x_max_m")] if isinstance(road, Mapping) else []
            if len(bounds) != 2 or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                                           for v in bounds) or bounds[0] > bounds[1]:
                item.reason = ("template run whose declaration has no usable carriageway x_min_m / x_max_m "
                               f"(wp5_decl.json carriageway: {road!r})")
                continue
            low, high = float(bounds[0]), float(bounds[1])
            geometry, layout, geo_source = {"_sha256": template.declaration("hazard").sha256}, "declared", \
                "declared_wp5_decl"
        elif facts.family != LEGACY_FAMILY:
            item.reason = (f"the legacy street geometry covers base_scene.family {LEGACY_FAMILY!r} scenes only "
                           f"(this one is {facts.family!r}); a declared carriageway is needed")
            continue
        else:
            try:
                geometry = _legacy_street()
                layout = lane_layout(facts)
                low, high = street_layout(geometry, layout)["carriageway_x_m"]["range"]
            except (DataFileError, KeyError, TypeError, ValueError) as exc:
                item.reason = f"legacy street geometry not readable: {exc}"
                continue
            geo_source = "legacy_fixed"
        manifest = ctx.evidence.manifest
        cs = world_colliders([b for b in manifest.bodies if b.id == vehicle.id], ctx.evidence.telemetry, 0)
        xs = [float(c.corners()[:, 0].min()) for c in cs.colliders if c.shape == BOX] \
            + [float(c.corners()[:, 0].max()) for c in cs.colliders if c.shape == BOX]
        if not xs:
            item.reason = f"{vehicle.id} has no sized box collider for its body"
            continue
        off_road = max(0.0, low - min(xs), max(xs) - high)
        item.as_built = {"off_road_m": off_road, "body_x_range_m": [min(xs), max(xs)], "carriageway_x_m": [low, high],
                         "layout": layout, "geometry_source": geo_source, "geometry_sha256": geometry["_sha256"]}
        item.satisfied = off_road <= limit + _GUARD
        where = ("wp5_decl.json carriageway (the hazard declaration)" if geo_source == "declared_wp5_decl" else
                 f"eval_v4/geometry/legacy_street.json layouts.{layout}.carriageway_x_m")
        item.check_source = (f"{THRESHOLDS_FILE}:checks.W2-LANE.threshold.off_road_max_m; {where}; "
                             f"geometry_source={geo_source}")
        item.detail = {"vehicle": vehicle.id, "geometry_source": geo_source}
    return items


# ---- evaluation ----------------------------------------------------------------------------------------

def _expected(ctx: EvalContext, constraint: Mapping) -> tuple[float | None, float | None, object, str | None, str | None]:
    """(lo, hi, JSON form, source prefix, problem) of a numeric constraint. A `default:<name>` constraint takes its
    range from the defaults file, cross-checked with the registered threshold; `problem` says why none can be had."""
    try:
        lo, hi, expected = expected_of(constraint)
    except (KeyError, TypeError, ValueError) as exc:
        return None, None, None, None, f"the constraint has no usable value or range: {exc}"
    if constraint["source"].startswith("default:"):
        rng, where, problem = _default_range(ctx, constraint)
        if problem is not None or rng is None:
            return None, None, expected, None, problem or "no range for the default"
        return rng[0], rng[1], list(rng), f"{where} (user U51)", None
    return lo, hi, expected, None, None


def _measure_item(ctx: EvalContext, sheet: Mapping, constraint: Mapping, quantities: Quantities) -> Item:
    task_id = sheet["task_id"]
    source = constraint["source"]
    kind = constraint["kind"]
    check_id = W2_SIZE_ID if (source.startswith("default:") and kind == "size") else KIND_CHECK_IDS[kind]
    item = Item(id=constraint["id"], kind=kind, subject=constraint["subject"], check_id=check_id,
                unit=constraint.get("unit"), source=source, expected=None,
                check_source=_constraint_source(task_id, constraint))
    if kind == "class":
        bound = quantities.bound[constraint["subject"]]
        item.satisfied, item.as_built = bound.bound, bound.describe()
        item.reason = None if bound.bound else bound.reason
        return item
    lo, hi, item.expected, where, problem = _expected(ctx, constraint)
    if problem is not None:
        item.reason = problem
        return item
    if where is not None:
        item.check_source = f"{where}; {item.check_source}"
    measures = quantities.read(constraint)
    chosen, satisfied = pick(measures, lo, hi)
    item.satisfied = satisfied
    item.detail = dict(chosen.detail)
    if len(measures) > 1:
        item.detail["candidates"] = [_json(m.value) if m.reason is None and m.unmet is None else (m.unmet or m.reason)
                                     for m in measures]
    if chosen.reason is not None:
        item.reason = chosen.reason
    elif chosen.unmet is not None:
        item.reason = f"the swept corridor of the commanded route {chosen.unmet.replace('_', ' ')}"
        item.as_built = None
        item.detail["unmet"] = chosen.unmet
    else:
        item.as_built = chosen.value
        if isinstance(chosen.value, Mapping):  # which of the alternative readings are within the constraint
            item.detail["within_tolerance_from"] = [
                name for name, v in chosen.value.items()
                if isinstance(v, (int, float)) and lo - _GUARD <= v <= hi + _GUARD]
    return item


def _signature(quantities: Quantities, constraint: Mapping):
    """What a deviation compares: (comparable value, reason). Every candidate counts, not only the nearest one."""
    if constraint["kind"] == "class":
        return quantities.class_signature(constraint), None
    measures = quantities.read(constraint)
    for m in measures:
        if m.reason is not None:
            return None, m.reason
    return [m.unmet if m.unmet is not None else _json(m.value) for m in measures], None


def _deviation(sig_gen0, sig_this) -> dict:
    (a, why_a), (b, why_b) = sig_gen0, sig_this
    if why_a or why_b:
        return {"from": None, "to": None, "changed": None, "reason": f"generation 0: {why_a}" if why_a else f"this execution: {why_b}"}
    simple_a = a[0] if len(a) == 1 and not isinstance(a[0], str) else a
    simple_b = b[0] if len(b) == 1 and not isinstance(b[0], str) else b
    return {"from": simple_a, "to": simple_b, "changed": not _equal(a, b), "reason": None}


TEMPLATE_REASON = "scene built from template, not compiled from the task text"  # ruling R-F3 (c)


def _new_result_block(reason: str, **extra) -> dict:
    block = {"status": "not_evaluable", "reason": reason, "score": None, "faithful": None, "constraints": [],
             "deviations": [], "locked_physics": [], "binding_basis": BINDING_BASIS, "bindings": {}, "counts": {},
             "route": None, "geometry_source": None}
    block.update(extra)
    return block


def _counts(items: Sequence[Item]) -> dict:
    out: dict[str, dict[str, int]] = {}
    for item in items:
        slot = out.setdefault(item.kind, {"ok": 0, "violated": 0, "deviated": 0, "not_evaluable": 0})
        slot[item.status] += 1
    return out


def _emit(result: dict, item: Item) -> None:
    subject = item.id if item.satisfied is not None else f"{item.id} [not_evaluable: {item.reason}]"
    value = item.as_built
    if item.kind == "class":
        value = {"bound": item.satisfied, "bodies": item.as_built.get("bodies"), "hazards": item.as_built.get("hazards")} \
            if isinstance(item.as_built, Mapping) else None
    add_check(result, LAYER, check_id=item.check_id, subject=subject, value=_json(value), threshold=_json(item.expected),
              unit=item.unit, passed=item.satisfied, source=item.check_source)


def phys_field_of_constraint(constraint: Mapping) -> str | None:
    """The registered W2-PHYS locked field that covers a sheet constraint's quantity, if any."""
    suffix = constraint["id"].partition(".")[2]
    if constraint["kind"] == "mass":
        return PHYS_FIELDS["mass"] if suffix == "mass" else PHYS_FIELDS["payload"] if suffix == "payload_mass" else None
    return None


def phys_field_of_locked(entry: str) -> str | None:
    owner, _, name = entry.partition(".")
    if owner == "robot" and name == "payload_kg":
        return PHYS_FIELDS["payload"]
    return PHYS_FIELDS.get(name) if name in ("mass", "friction", "bounciness", "drag") else None


def registered_locked_fields(ctx: EvalContext) -> set[str]:
    """The `field` of every entry of checks.W2-PHYS.locked in the registered thresholds (empty if not available:
    then W2-PHYS does not run either and FAITH.deviation is the only deviation check)."""
    try:
        entries = threshold(ctx.thresholds, "checks.W2-PHYS.locked")
    except ThresholdsError:
        return set()
    return {e["field"] for e in entries if isinstance(e, Mapping) and isinstance(e.get("field"), str)}


def phys_labels(field: str, owner: str | None, ids: set[str], gen0_scene: Mapping, scene: Mapping) -> list[str]:
    """The labels W2-PHYS gives (`locked:<label>`) to the items of `field` that belong to the bound bodies `ids`
    (`owner` None: every robot / material)."""
    if field == PHYS_FIELDS["mass"]:
        return [f"bodies[{i}].mass_kg" for i in sorted(ids)]
    if field == PHYS_FIELDS["payload"]:
        keys = sorted(k for sc in (gen0_scene, scene) for k in robot_payloads(sc)
                      if owner is None or any(robot_key_matches(k, i) for i in ids))
        return [f"base_scene/robots/{k}/payload/mass_kg" for k in dict.fromkeys(keys)]
    if field == PHYS_FIELDS["friction"]:  # shared with bounciness: the whole material entry is compared
        mids = sorted({e.get("material_id") for sc in (gen0_scene, scene) for e in sc.get("part_materials") or ()
                       if isinstance(e, Mapping) and e.get("body_id") in ids and isinstance(e.get("material_id"), str)})
        return [f"materials[{m}]" for m in mids]
    return [field]  # buoyancy: one block


def phys_changed(ctx: EvalContext, result: dict, field: str, labels: Sequence[str]) -> tuple[bool | None, str]:
    """Did W2-PHYS find a generation-0-to-scored deviation in the locked items `labels`? Taken from the W2-PHYS checks
    already in the result when they are there, else from W2-PHYS's own locked rule on the same two scenes (so the
    answer cannot differ and does not depend on which layer ran first). Returns (changed, check_ref)."""
    refs = [f"locked:{label}" for label in labels]
    reference = "W2-PHYS " + ("; ".join(refs) if refs else f"({field})")
    found = [c for c in result["scene"]["checks"]
             if c["check_id"] == PHYS_ID and c["subject"].split(" [")[0] in refs]
    if found:
        return any(c["passed"] is False for c in found), reference
    rule = LOCKED_RULES.get(field)
    if rule is None:
        return None, reference
    exists = part_exists_test(built_parts(getattr(ctx.evidence.manifest, "bodies", None)), ctx.evidence.job.scene)
    items = [i for i in rule(ctx.gen0_job.scene, ctx.evidence.job.scene, exists) if i.label in labels]
    return any(i.verdict == DEVIATION for i in items), reference


def _deviation_checks(result: dict, task_id: str, items: Sequence[Item], locked_only: Sequence[dict]) -> None:
    """FAITH.deviation checks. A quantity in W2-PHYS's registered locked set (`check_ref` set) has its check there and
    none here."""
    for item in items:
        if item.deviation is None or item.deviation.get("check_ref") \
                or (item.kind == "class" and item.deviation["changed"] is not True):
            continue  # a class constraint reports a deviation only when its binding changed
        d = item.deviation
        subject = item.id if d["changed"] is not None else f"{item.id} [not_evaluable: {d['reason']}]"
        add_check(result, LAYER, check_id=DEVIATION_ID, subject=subject, value=_json(d["to"]), threshold=_json(d["from"]),
                  unit=item.unit, passed=None if d["changed"] is None else not d["changed"],
                  source=f"constraint sheet {task_id}: {item.id}; generation 0 job.json scene against this execution's")
    for row in locked_only:
        if row.get("check_ref"):
            continue
        subject = row["id"] if row["changed"] is not None else f"{row['id']} [not_evaluable: {row['reason']}]"
        add_check(result, LAYER, check_id=DEVIATION_ID, subject=subject, value=_json(row["to"]), threshold=_json(row["from"]),
                  unit=None, passed=None if row["changed"] is None else not row["changed"],
                  source=f"constraint sheet {task_id}: locked_physics {row['entry']}; generation 0 job.json scene against this execution's")


def _deviation_rows(ctx: EvalContext, items: Sequence[Item]) -> list[dict]:
    return [{"what": item.id, "kind": item.kind, "from": item.deviation["from"], "to": item.deviation["to"],
             "unit": item.unit, "category": "locked_physics" if item.locked else "constrained_quantity", "scored": True,
             "generation": None, "from_candidate": ctx.gen0_job.candidate_id, "to_candidate": ctx.evidence.job.candidate_id,
             "declared_by_pipeline": None, "check_ref": item.deviation.get("check_ref")}
            for item in items if item.deviation is not None and item.deviation["changed"] is True]


def evaluate(ctx: EvalContext, result: dict) -> None:
    """Record the faithfulness checks of this execution and `result["scene"]["faithfulness"]`.

    Without a constraint sheet the block says not_evaluable and nothing is checked, except W2-LANE.start, which needs
    no sheet. A scene the evidence cannot describe is not_evaluable with the reason.

    A WP5 template run (ruling R-F3 (c)): the scene is built from the template, not compiled from the task text, so no
    constraint of a sheet is scored (FAITH.*, W2-SIZE): only W2-LANE.start (against the declared carriageway), and the
    block's status is `not_applicable` with that reason."""
    if ctx.template is not None:
        try:
            built = built_facts(ctx.evidence)
        except (EvidenceError, KeyError, IndexError, ValueError, TypeError) as exc:
            result["scene"]["faithfulness"] = _new_result_block(f"the built scene cannot be read: {exc}")
            return
        for item in lane_start_items(ctx, built, None, None):
            _emit(result, item)
        result["scene"]["faithfulness"] = _new_result_block(TEMPLATE_REASON, status="not_applicable",
                                                            geometry_source="declared_wp5_decl")
        set_scene_status(result)
        return
    sheet = ctx.constraint_sheet
    try:
        built = built_facts(ctx.evidence)
    except (EvidenceError, KeyError, IndexError, ValueError, TypeError) as exc:
        result["scene"]["faithfulness"] = _new_result_block(f"the built scene cannot be read: {exc}")
        return
    quantities = Quantities(sheet, built) if sheet is not None else None
    lane = lane_start_items(ctx, built, sheet, quantities.bound if quantities else None)
    if sheet is None:
        for item in lane:
            _emit(result, item)
        result["scene"]["faithfulness"] = _new_result_block("no constraint sheet in the context")
        set_scene_status(result)
        return

    task_id = sheet["task_id"]
    constraints = [c for c in sheet["constraints"] if c["source"].partition(":")[0] in SCORED_SOURCES]
    locked_entries = list(sheet.get("locked_physics") or ())
    locked_keys = {locked_key(e) for e in locked_entries} - {None}
    ranges = {}
    for c in constraints:
        if c["kind"] != "class":
            lo, hi, _, _, problem = _expected(ctx, c)
            if problem is None:
                ranges[c["id"]] = (lo, hi)
    quantities.select(constraints, ranges)
    items = [_measure_item(ctx, sheet, c, quantities) for c in constraints]
    for item, constraint in zip(items, constraints):
        item.locked = (constraint["kind"], constraint["subject"], constraint["id"].partition(".")[2]) in locked_keys
    items += lane

    # ---- generation 0 against this execution (job.json scenes)
    locked_only: list[dict] = []
    controller: list[dict] = []
    if ctx.role in DEVIATION_ROLES:
        gen0_q, this_q = Quantities(sheet, spec_facts(ctx.gen0_job)), Quantities(sheet, spec_facts(ctx.evidence.job))
        gen0_q.select(constraints, ranges)
        this_q.select(constraints, ranges)
        phys_locked = registered_locked_fields(ctx)

        def owned_ids(subject: str) -> tuple[str | None, set[str]]:
            ids = {b.id for q in (gen0_q, this_q) for b in q.active[subject].bodies} if subject in sheet["bindings"] else set()
            return (subject if subject in sheet["bindings"] and ids else None), ids

        for item, constraint in zip(items, constraints):
            item.deviation = _deviation(_signature(gen0_q, constraint), _signature(this_q, constraint))
            field = phys_field_of_constraint(constraint)
            if field in phys_locked:  # W2-PHYS reports this change; FAITH.deviation only records it
                owner, ids = owned_ids(constraint["subject"])
                changed, ref = phys_changed(ctx, result, field, phys_labels(field, owner, ids, ctx.gen0_job.scene,
                                                                           ctx.evidence.job.scene))
                item.deviation = {**item.deviation, "changed": changed, "reason": None, "check_ref": ref}
        constrained = {(c["kind"], c["subject"], c["id"].partition(".")[2]) for c in constraints}
        for entry in locked_entries:
            if locked_key(entry) in constrained:
                continue
            a, why_a = locked_value(entry, ctx.gen0_job.scene, gen0_q)
            b, why_b = locked_value(entry, ctx.evidence.job.scene, this_q)
            changed = None if (why_a or why_b) else not _equal(_json(a), _json(b))
            ref = None
            field = phys_field_of_locked(entry)
            if field in phys_locked:
                owner, ids = owned_ids(entry.partition(".")[0])
                changed, ref = phys_changed(ctx, result, field, phys_labels(field, owner, ids, ctx.gen0_job.scene,
                                                                           ctx.evidence.job.scene))
            locked_only.append({"id": entry, "entry": entry, "from": a, "to": b, "changed": changed,
                                "reason": why_a or why_b, "check_ref": ref})
        for path, a, b in controller_deviations(ctx.gen0_job.scene, ctx.evidence.job.scene):
            controller.append({"what": path, "from": _json(a), "to": _json(b), "unit": None,
                               "category": "controller_or_solver", "scored": False, "generation": None,
                               "from_candidate": ctx.gen0_job.candidate_id, "to_candidate": ctx.evidence.job.candidate_id,
                               "declared_by_pipeline": None, "check_ref": None})

    # ---- checks
    for item in items:
        _emit(result, item)
    if ctx.role in DEVIATION_ROLES:
        _deviation_checks(result, task_id, [i for i in items if i.kind != "lane"], locked_only)

    deviations = _deviation_rows(ctx, [i for i in items if i.kind != "lane"])
    deviations += [{"what": r["id"], "kind": "locked", "from": _json(r["from"]), "to": _json(r["to"]), "unit": None,
                    "category": "locked_physics", "scored": True, "generation": None,
                    "from_candidate": ctx.gen0_job.candidate_id, "to_candidate": ctx.evidence.job.candidate_id,
                    "declared_by_pipeline": None, "check_ref": r.get("check_ref")}
                   for r in locked_only if r["changed"] is True]
    deviations += controller

    statuses = [i.status for i in items]
    locked_changed = any(r["changed"] is True for r in locked_only) or any(
        i.locked and i.status == "deviated" for i in items)
    failing = any(s in ("violated", "deviated") for s in statuses) or locked_changed
    unknown = (any(s == "not_evaluable" for s in statuses) or any(r["changed"] is None for r in locked_only)
               or any(i.deviation is not None and i.deviation["changed"] is None for i in items))
    faithful = False if failing else (None if unknown else True)
    total = len(items)
    read_route = quantities.route_if_read
    route = read_route if isinstance(read_route, RouteInfo) else None
    result["scene"]["faithfulness"] = {
        "status": "evaluated", "reason": None,
        "score": (statuses.count("ok") / total) if total else None, "faithful": faithful,
        "constraints": [i.describe() for i in items], "deviations": deviations,
        "locked_physics": [{"entry": e, "also_constraint": locked_key(e) in {(c["kind"], c["subject"], c["id"].partition(".")[2])
                                                                                for c in constraints},
                            "deviated": next((r["changed"] for r in locked_only if r["entry"] == e), None)}
                           for e in locked_entries],
        "binding_basis": BINDING_BASIS, "bindings": quantities.bindings_description(),
        "counts": _counts(items), "route": route.describe() if route else None,
        "route_unreadable": read_route if isinstance(read_route, str) else None,
        "geometry_source": "legacy_fixed" if lane else None,
        "capability_constraints_not_scored": [c["id"] for c in sheet["constraints"] if c["source"].startswith("capability:")],
    }
    set_scene_status(result)


def set_scene_status(result: dict) -> None:
    """Scene status from every check of the scene layer, whoever wrote it: a failed check makes it `fail` (unless the
    only failure is INFEASIBLE, which makes it `infeasible_for_robot`); `ok` only if nothing was decided before and at
    least one check passed. Order independent."""
    scene = result["scene"]
    failed = [c for c in scene["checks"] if c["passed"] is False]
    if any(c["check_id"] != "INFEASIBLE" for c in failed):
        scene["status"] = "fail"
    elif failed:
        scene["status"] = "infeasible_for_robot"
    elif scene["status"] == "not_evaluable" and any(c["passed"] is True for c in scene["checks"]):
        scene["status"] = "ok"
