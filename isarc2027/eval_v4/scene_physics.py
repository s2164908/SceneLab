"""Scene layer, physics checks: W2-PEN, W2-FLOAT, W2-REST, W2-PHYS (registered in wp2_thresholds_v2.json).

Layer convention (context.py): `evaluate(ctx, result)` records checks with `output.add_check` and sets
`result["scene"]["status"]` (below). Every threshold is read from `ctx.thresholds` with `thresholds.threshold`;
nothing numeric about a limit is written in this file. Each check carries the `source` of its threshold.

Frames and windows
------------------
* The t = 0 frame is the telemetry row whose time is 0 (`Telemetry.t0_index`: the nearest frame, within half a
  step). Every legacy evidence directory has one exactly (step 0.02 s). It is the last frame of the pre-roll, the
  state the episode starts from. If a run has no frame near t = 0, W2-PEN / W2-FLOAT / W2-REST report
  not_evaluable.
* W2-PEN and W2-FLOAT are evaluated at the t = 0 frame ("at t = 0"; "rest segment only, not at impact instants":
  for legacy runs the rest segment is the pre-roll and its end is t = 0, so nothing from the episode is used).
* W2-REST window: from the first telemetry row (the start of the pre-roll, t between -2.16 and -1.98 s in the dev
  set) to the t = 0 frame, as registered for legacy runs ("preroll [-2.02, 0] s, flagged short_window"). The
  registered v4 rule ("a dedicated rest segment if C adds one") has no marker in the evidence yet, so every
  run is treated as legacy: the check's `source` carries `short_window`, and `value.window_s` the exact window.
  Displacement is start to end of the window, rotation the angle between the first and the last frame, speed the
  speed at t = 0; the largest excursion from the start and the largest rotation inside the window are reported
  beside them (not thresholded). Props are held frozen until the episode starts, so the legacy window can show
  nothing: when a body's position and rotation are identical in every frame of the window (the velocity columns
  are ignored, 1e-5 m/s noise on a frozen pose is not motion) the check is recorded as not evaluable
  (`[held during preroll]`, passed None) with its values (zeros) kept (rulings R-T3a, R-T3e). A body whose pose
  varies in the window is decided as usual.

Which bodies
------------
`classify_body` sorts the manifest bodies. W2-PEN compares every pair of colliders of different bodies (the links
of one articulation share a body id and are never compared). W2-FLOAT and W2-REST apply to props only: bodies of
the manifest collection `bodies` (role `dynamic` = dynamic prop, anything else = kinematic prop, the builder makes
`static` bodies kinematic) and to actors whose job.json `actor_kind` is a prop kind (the dropped ball). Never to
the ground (collection `shell`), hazard geometry, or actors (robots, humanoids, vehicles, pedestrians): a body
whose id is a robot of the job (`robot_ids`) or an actor of a non-prop kind is an actor whatever its manifest
collection (ruling R-T3b: the ball-drop wordings build the Jackal's chassis as a static body called `jackal`).

Subjects, values and the not-evaluable cases
--------------------------------------------
One check per subject. The subject is the body id (PEN: the two ids joined by `~`, sorted), optionally followed
by one bracketed tag: `[unsized]` (a collider whose size is unknown, a mesh the robot card does not size: value null,
passed None, never "no overlap"; the Jackal's wheel meshes are the card's cylinders, ruling R-T8a, see
`sheets.card_mesh_shapes`), `[approx]` (the deepest pair involves a wheel sphere stand-in, a mesh box, or a cylinder
against a sphere / capsule),
`[no_support_surface]` (W2-FLOAT: no surface under the body in the manifest, e.g. over a pit whose floor is not
in the manifest: gap null, failed; a body sunk into its support keeps a negative gap and is decided as usual),
`[exempt:<binding>]` (W2-FLOAT, listed in the constraint sheet's `allow_unsupported`: the values are reported,
passed True), `[held during preroll]` (W2-REST, passed None, values kept), `[not_evaluable: <reason>]` (value null,
passed None).
W2-FLOAT and W2-REST have several registered quantities, so their `value` and `threshold` are objects with the
registered key names. Continuous values are always reported, also when the check passes.

W2-PHYS (registration v2, `wp2_thresholds_v2.json`). Ranges: dynamic friction and restitution of the materials
the built parts use and of every material pair, and the buoyancy drags. Locked set: the registered `locked` entries
(WP7-v1 5.1 `LOCKED_FIELDS`: materials, material_pairs, part_materials, part_collisions, bodies[].mass_kg, stepping,
buoyancy, stabiliser, robot payload mass), each with the rule text the file gives; `LOCKED_RULES` implements them by
`field`, and an entry with no rule is a not_evaluable check, never dropped. Generation 0's scene is compared with the
scored execution's (roles selected and final only; gen0 emits no locked check): the hazard scene and, when both
executions have one, the control scene (subjects prefixed `locked:control:`). A deviation fails; allowed additions
(a new material, a new part_materials / part_collisions entry) are passed checks tagged `[allowed_new]`; a
generation-0 part entry that is gone while its part is not built in the scored execution (build_manifest.json
bodies[].parts; the control bodies for the control scene) is a passed check tagged `[part_missing]`, while with the part
built it is a deviation (without manifest data: the body being in the scored scene's bodies counts as built); a
robot on one side only is tagged `[robot_one_side]`. Value is the scored value, threshold the generation-0 value.

Scene status: "fail" when any check of this module failed; otherwise "ok" when at least one check was evaluated
and the status was still not_evaluable. Unsized colliders and the like do not block "ok" (they are listed as
passed None checks). A status set by another scene module is never lowered to "ok".
"""

import copy
import math
import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from eval_v4.context import ContextSlotMissing, EvalContext
from eval_v4.evidence import Body, Telemetry
from eval_v4.sheets import robot_mesh_shapes
from eval_v4.geometry import (
    BOX, SPHERE, Collider, ColliderSet, SupportSurface, candidate_pairs, find_supports, ground_surfaces,
    penetration, point_polygon_margin, top_surfaces, world_colliders,
)
from eval_v4.output import add_check
from eval_v4.thresholds import ThresholdsError, threshold

LAYER = "scene"
PEN, FLOAT, REST, PHYS = "W2-PEN", "W2-FLOAT", "W2-REST", "W2-PHYS"
CHECK_IDS = (PEN, FLOAT, REST, PHYS)
THRESHOLDS_FILE = "wp2_thresholds_v2.json"

# body classes
GROUND, HAZARD, ACTOR, DYNAMIC_PROP, KINEMATIC_PROP, OTHER = (
    "ground", "hazard", "actor", "dynamic_prop", "kinematic_prop", "other")
PROP_BODIES = (DYNAMIC_PROP, KINEMATIC_PROP)
# job.json actor kinds that are physics-driven props, not agents (the ball of the drop task); every other kind
# (jackal, humanoid, car, ...) and an actor with no job.json entry is an actor.
PROP_ACTOR_KINDS = frozenset({"ball"})


class _Missing:
    """A locked value absent from a scene (reported as null)."""

    def __repr__(self) -> str:
        return "MISSING"


MISSING = _Missing()


# ---- thresholds -------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Limits:
    """Everything this module reads from the threshold file, read once so a missing entry stops the layer
    before any check is recorded."""

    depth_max_m: float
    gap_max_m: float
    com_inside_support: bool
    displacement_max_m: float
    final_speed_max_m_s: float
    rotation_max_deg: float
    ranges: Mapping[str, tuple[float, float]]
    locked: tuple[Mapping, ...]  # registered entries {field, keyed_by, rule}

    @staticmethod
    def read(data: Mapping) -> "Limits":
        get = lambda path: threshold(data, f"checks.{path}")  # noqa: E731
        ranges = {}
        for name in ("dynamic_friction", "restitution", "buoyancy_linear_drag", "buoyancy_angular_drag"):
            lo, hi = get(f"{PHYS}.ranges.{name}")
            ranges[name] = (float(lo), float(hi))
        locked = get(f"{PHYS}.locked")
        if not (isinstance(locked, Sequence) and not isinstance(locked, str)
                and all(isinstance(x, Mapping) and isinstance(x.get("field"), str) for x in locked)):
            raise ThresholdsError(f"checks.{PHYS}.locked must be a list of objects with a `field` (registration v2)")
        return Limits(
            depth_max_m=float(get(f"{PEN}.threshold.depth_max_m")),
            gap_max_m=float(get(f"{FLOAT}.threshold.gap_max_m")),
            com_inside_support=bool(get(f"{FLOAT}.threshold.com_inside_support")),
            displacement_max_m=float(get(f"{REST}.threshold.displacement_max_m")),
            final_speed_max_m_s=float(get(f"{REST}.threshold.final_speed_max_m_s")),
            rotation_max_deg=float(get(f"{REST}.threshold.rotation_max_deg")),
            ranges=ranges, locked=tuple(locked))


def _src(path: str) -> str:
    return f"{THRESHOLDS_FILE}:checks.{path}"


# ---- which bodies -----------------------------------------------------------------------------------

def actor_kinds(scene: Mapping) -> dict[str, str]:
    """actor id -> actor_kind from a job.json scene (the `actors` list, or an object keyed by actor id)."""
    actors = scene.get("actors")
    items = actors.items() if isinstance(actors, Mapping) else enumerate(actors or ())
    kinds = {}
    for key, actor in items:
        if isinstance(actor, Mapping):
            actor_id = actor.get("actor_id", key if isinstance(key, str) else None)
            if isinstance(actor_id, str) and isinstance(actor.get("actor_kind"), str):
                kinds[actor_id] = actor["actor_kind"]
    return kinds


_INSTANCE_SUFFIX = re.compile(r"_\d+$")


def robot_ids(scene: Mapping) -> set[str]:
    """Ids of the robots of a job.json scene: the keys of `base_scene.robots` (`jackal_0`) and each key without its
    instance number (`jackal`). The ball-drop wordings build the Jackal's chassis as a static body called `jackal`
    that is in neither `actors` nor under its robot key, so the key without the number is what names it."""
    base = scene.get("base_scene")
    robots = base.get("robots") if isinstance(base, Mapping) else None
    ids: set[str] = set()
    for key in robots if isinstance(robots, Mapping) else ():
        if isinstance(key, str):
            ids |= {key, _INSTANCE_SUFFIX.sub("", key)}
    return ids


def classify_body(body: Body, kinds: Mapping[str, str], robots: Collection[str] = ()) -> str:
    """ground | hazard | actor | dynamic_prop | kinematic_prop | other (see the module docstring).

    `kinds` is `actor_kinds(scene)`, `robots` is `robot_ids(scene)`. A body whose id is a robot, or an actor of a
    non-prop kind, is an actor whatever its manifest collection."""
    if body.collection == "shell":
        return GROUND
    if body.collection == "hazards":
        return HAZARD
    if body.id in robots or (body.id in kinds and kinds[body.id] not in PROP_ACTOR_KINDS):
        return ACTOR
    if body.collection == "actors":
        if kinds.get(body.id) in PROP_ACTOR_KINDS:
            return KINEMATIC_PROP if body.role == "kinematic_actor" else DYNAMIC_PROP
        return ACTOR
    if body.collection == "bodies":
        return DYNAMIC_PROP if body.role == "dynamic" else KINEMATIC_PROP
    return OTHER


def exempt_bodies(sheet: Mapping | None, bodies: Iterable[Body]) -> dict[str, str]:
    """body id -> binding name, for the bodies a constraint sheet exempts from W2-FLOAT (`allow_unsupported`).

    Provisional binding: a body belongs to a binding when its id is the binding's name or one of its
    `catalogue_classes` (the dev set's body ids are catalogue class names). The faithfulness layer (DESIGN 2.3.2)
    resolves bindings by catalogue class and role; this function is the one place to switch to it. With no sheet
    nothing is exempt."""
    if not sheet:
        return {}
    bindings = sheet.get("bindings") or {}
    exempt: dict[str, str] = {}
    for name in sheet.get("allow_unsupported") or ():
        binding = bindings.get(name) if isinstance(bindings, Mapping) else None
        classes = set(binding.get("catalogue_classes") or ()) if isinstance(binding, Mapping) else set()
        for body in bodies:
            if body.id == name or body.id in classes:
                exempt.setdefault(body.id, name)
    return exempt


# ---- small helpers ----------------------------------------------------------------------------------

def _f(value) -> float:
    return float(value)


def _tag(subject: str, tag: str | None) -> str:
    return subject if not tag else f"{subject} [{tag}]"


def _not_evaluable(result: dict, check_id: str, subject: str, reason: str, threshold_value, unit, source: str) -> None:
    add_check(result, LAYER, check_id=check_id, subject=_tag(subject, f"not_evaluable: {reason}"), value=None,
              threshold=threshold_value, unit=unit, passed=None, source=source)


def _volume(c: Collider) -> float:
    if c.shape == BOX:
        return float(8.0 * np.prod(c.half_extents))
    ball = 4.0 / 3.0 * math.pi * c.radius ** 3
    if c.shape == SPHERE:
        return ball
    return ball + math.pi * c.radius ** 2 * 2.0 * c.half_segment  # capsule


def _centre_xz(colliders: Sequence[Collider]) -> np.ndarray:
    """Centre of mass proxy in the horizontal plane: the volume-weighted mean of the collider centres."""
    weights = np.array([_volume(c) for c in colliders])
    centres = np.array([c.center[[0, 2]] for c in colliders])
    if not weights.sum() > 0.0:
        return centres.mean(axis=0)
    return (centres * weights[:, None]).sum(axis=0) / weights.sum()


# ---- W2-PEN -----------------------------------------------------------------------------------------

def _check_penetration(result: dict, cs: ColliderSet, limits: Limits) -> None:
    source = _src(f"{PEN}.threshold.depth_max_m")
    deepest: dict[tuple[str, str], tuple[float, bool]] = {}
    for i, j in candidate_pairs(cs.colliders, margin=0.0):
        a, b = cs.colliders[i], cs.colliders[j]
        pen = penetration(a, b)
        if pen.depth is None:  # cannot happen for sized colliders; never read as "no overlap"
            continue
        key = tuple(sorted((a.body_id, b.body_id)))
        if key not in deepest or pen.depth > deepest[key][0]:
            deepest[key] = (pen.depth, pen.approx)
    for key in sorted(deepest):
        depth, approx = deepest[key]
        add_check(result, LAYER, check_id=PEN, subject=_tag("~".join(key), "approx" if approx else None),
                  value=_f(depth), threshold=limits.depth_max_m, unit="m", passed=depth <= limits.depth_max_m,
                  source=source)
    for c in cs.unsized:
        add_check(result, LAYER, check_id=PEN,
                  subject=_tag(f"{c.body_id}/{c.part_id}#{c.collider_index}", "unsized"), value=None,
                  threshold=limits.depth_max_m, unit="m", passed=None, source=source)
    for s in cs.skipped:
        _not_evaluable(result, PEN, f"{s.body_id}/{s.part_id}#{s.collider_index}", s.reason, limits.depth_max_m, "m",
                       source)


# ---- W2-FLOAT ---------------------------------------------------------------------------------------

def _float_threshold(limits: Limits) -> dict:
    return {"gap_max_m": limits.gap_max_m, "com_inside_support": limits.com_inside_support}


def _check_support(result: dict, ctx: EvalContext, cs: ColliderSet, limits: Limits) -> None:
    manifest = ctx.evidence.manifest
    kinds, robots = actor_kinds(ctx.evidence.job.scene), robot_ids(ctx.evidence.job.scene)
    exempt = exempt_bodies(ctx.constraint_sheet, manifest.bodies)
    source = _src(f"{FLOAT}.threshold")
    expected = _float_threshold(limits)
    surfaces: list[SupportSurface] = ground_surfaces(manifest) + top_surfaces(cs.colliders)
    for body in manifest.bodies:
        if classify_body(body, kinds, robots) not in PROP_BODIES:
            continue
        sized = [c for c in cs.of_body(body.id) if c.sized]
        if not sized:
            _not_evaluable(result, FLOAT, body.id, "no sized collider", expected, "m", source)
            continue
        base = min(sized, key=lambda c: c.min_y)
        com = _centre_xz(sized)
        # A surface counts as the body's support when it is not above the body's top: a body sunk into its support
        # (deeper than the gap threshold, penetration is W2-PEN's job) keeps a negative gap, and the surface it is
        # sunk into wins over the floor below it. In a scene without interpenetration this is the surface at or below
        # the lowest point, as before.
        reach = max(limits.gap_max_m, base.max_y - base.min_y)
        contacts = find_supports(base, surfaces, tolerance=reach, point_xz=com, exclude_body_ids=(body.id,))
        below = [c for c in contacts if c.at_or_below]
        if not below:  # genuinely nothing under it in the manifest: report null, never invent a floor
            value, passed, tag = {"gap_m": None, "com_margin_m": None, "com_inside_support": None}, False, \
                "no_support_surface"
        else:
            gap = below[0].gap
            standing = [c for c in below if c.gap <= limits.gap_max_m] or below[:1]
            inside = any(c.point_inside for c in standing)
            margin = max(point_polygon_margin(com, c.surface.polygon) for c in standing)
            value = {"gap_m": _f(gap), "com_margin_m": _f(margin), "com_inside_support": bool(inside)}
            passed = gap <= limits.gap_max_m and (inside or not limits.com_inside_support)
            tag = None
        if body.id in exempt:
            passed, tag = True, f"exempt:{exempt[body.id]}"
        add_check(result, LAYER, check_id=FLOAT, subject=_tag(body.id, tag), value=value, threshold=expected, unit="m",
                  passed=passed, source=source)


# ---- W2-REST ----------------------------------------------------------------------------------------

def _rotation_angles_deg(q0: np.ndarray, qs: np.ndarray) -> np.ndarray:
    """Angle (degrees) of the rotation taking quaternion q0 to each row of qs (both xyzw, unit)."""
    x1, y1, z1, w1 = qs.T
    cx, cy, cz, cw = -q0[0], -q0[1], -q0[2], q0[3]
    rw = w1 * cw - x1 * cx - y1 * cy - z1 * cz
    rx = w1 * cx + x1 * cw + y1 * cz - z1 * cy
    ry = w1 * cy - x1 * cz + y1 * cw + z1 * cx
    rz = w1 * cz + x1 * cy - y1 * cx + z1 * cw
    return np.degrees(2.0 * np.arctan2(np.sqrt(rx * rx + ry * ry + rz * rz), np.abs(rw)))


def _identical(frames: np.ndarray) -> bool:
    """Every frame (axis 0) equals the first one, exactly."""
    return bool(np.all(frames == frames[0]))


def _body_column(body: Body, telemetry: Telemetry) -> int | None:
    for part in body.parts:
        key = part.telemetry_key
        if key is not None and telemetry.has(*key):
            return telemetry.column(*key)
    return None


def _rest_threshold(limits: Limits) -> dict:
    return {"displacement_max_m": limits.displacement_max_m, "final_speed_max_m_s": limits.final_speed_max_m_s,
            "rotation_max_deg": limits.rotation_max_deg}


# legacy runs: the window is the pre-roll and is short; the flag is part of the source
REST_SOURCE_SUFFIX = "; window=legacy_preroll; short_window"


def _check_rest(result: dict, ctx: EvalContext, i0: int, limits: Limits) -> None:
    ev = ctx.evidence
    tel = ev.telemetry
    kinds, robots = actor_kinds(ev.job.scene), robot_ids(ev.job.scene)
    expected = _rest_threshold(limits)
    source = _src(f"{REST}.threshold") + REST_SOURCE_SUFFIX
    for body in ev.manifest.bodies:
        if classify_body(body, kinds, robots) not in PROP_BODIES:
            continue
        column = _body_column(body, tel)
        if column is None:
            _not_evaluable(result, REST, body.id, "no telemetry for the body", expected, None, source)
            continue
        if i0 < 1:
            _not_evaluable(result, REST, body.id, "the rest window has fewer than two frames", expected, None, source)
            continue
        position = tel.position[: i0 + 1, column]
        rotation = tel.rotation[: i0 + 1, column]
        excursion = np.linalg.norm(position - position[0], axis=1)
        angles = _rotation_angles_deg(rotation[0], rotation)
        speed = float(np.linalg.norm(tel.velocity[i0, column]))
        value = {"displacement_m": _f(excursion[-1]), "final_speed_m_s": speed, "rotation_deg": _f(angles[-1]),
                 "max_excursion_m": _f(excursion.max()), "max_rotation_deg": _f(angles.max()),
                 "window_s": [_f(tel.t[0]), _f(tel.t[i0])]}
        passed = (value["displacement_m"] <= limits.displacement_max_m
                  and speed <= limits.final_speed_max_m_s and value["rotation_deg"] <= limits.rotation_max_deg)
        window = slice(0, i0 + 1)
        if all(_identical(a[window, column]) for a in (tel.position, tel.rotation)):
            # held frozen through the pre-roll (R-T3a, R-T3e: pose only, velocity noise on a frozen pose is not
            # motion): the window cannot show instability, so it decides nothing
            passed, tag = None, "held during preroll"
        else:
            tag = None
        add_check(result, LAYER, check_id=REST, subject=_tag(body.id, tag), value=value, threshold=expected,
                  unit=None, passed=passed, source=source)


# ---- W2-PHYS ----------------------------------------------------------------------------------------

def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _range_check(result: dict, subject: str, value, range_name: str, limits: Limits) -> None:
    lo, hi = limits.ranges[range_name]
    source = _src(f"{PHYS}.ranges.{range_name}")
    if not _is_number(value):
        _not_evaluable(result, PHYS, subject, "value missing or not a number", [lo, hi], None, source)
        return
    add_check(result, LAYER, check_id=PHYS, subject=subject, value=_f(value), threshold=[lo, hi], unit=None,
              passed=lo <= value <= hi, source=source)


def _used_material_ids(ctx: EvalContext) -> list[str]:
    ids = {p.material_id for b in ctx.evidence.manifest.bodies for p in b.parts if p.material_id}
    for entry in ctx.evidence.job.scene.get("part_materials") or ():
        if isinstance(entry, Mapping) and isinstance(entry.get("material_id"), str):
            ids.add(entry["material_id"])
    return sorted(ids)


def _check_ranges(result: dict, ctx: EvalContext, limits: Limits) -> None:
    """Dynamic friction and restitution of every material the built parts use and of every material pair, and the
    buoyancy drags, against the registered ranges. Materials the scene defines but no part uses (water) are not
    checked."""
    scene = ctx.evidence.job.scene
    library = scene.get("materials")
    library = library if isinstance(library, Mapping) else {}
    for mid in _used_material_ids(ctx):
        entry = library.get(mid)
        if not isinstance(entry, Mapping):
            _not_evaluable(result, PHYS, f"material:{mid}", "not defined in the job's materials", None, None,
                           _src(f"{PHYS}.ranges"))
            continue
        _range_check(result, f"material:{mid}.dynamic_friction", entry.get("dynamic_friction"), "dynamic_friction",
                     limits)
        _range_check(result, f"material:{mid}.restitution", entry.get("bounciness"), "restitution", limits)
    for pair in scene.get("material_pairs") or ():
        if not isinstance(pair, Mapping):
            continue
        name = "|".join(sorted((str(pair.get("material_a")), str(pair.get("material_b")))))
        _range_check(result, f"material_pair:{name}.friction", pair.get("friction"), "dynamic_friction", limits)
        _range_check(result, f"material_pair:{name}.restitution", pair.get("restitution"), "restitution", limits)
    buoyancy = scene.get("buoyancy")
    if isinstance(buoyancy, Mapping):
        _range_check(result, "buoyancy.linear_drag", buoyancy.get("linear_drag"), "buoyancy_linear_drag", limits)
        _range_check(result, "buoyancy.angular_drag", buoyancy.get("angular_drag"), "buoyancy_angular_drag", limits)


# Verdicts of one locked item. Only "deviation" fails W2-PHYS; the others are recorded as passed checks and the
# subject carries the tag.
OK, DEVIATION, ALLOWED_NEW, PART_MISSING, ROBOT_ONE_SIDE = (
    "ok", "deviation", "allowed_new", "part_missing", "robot_one_side")
_VERDICT_TAGS = {OK: None, DEVIATION: None, ALLOWED_NEW: "allowed_new", PART_MISSING: "part_missing",
                 ROBOT_ONE_SIDE: "robot_one_side"}


@dataclass(frozen=True)
class LockedItem:
    label: str  # field and key, e.g. "materials[wood]"
    gen0: object  # MISSING when absent from the generation-0 scene
    this: object  # MISSING when absent from the scored scene
    verdict: str


def _entries(scene: Mapping, key: str) -> list[Mapping]:
    return [e for e in (scene.get(key) or ()) if isinstance(e, Mapping)]


def _get(value: object, *path: str):
    for key in path:
        value = value.get(key, MISSING) if isinstance(value, Mapping) else MISSING
    return value


def _compare(label: str, gen0: object, this: object) -> LockedItem:
    return LockedItem(label, gen0, this, OK if gen0 == this else DEVIATION)


def _by_key(scene: Mapping, list_key: str, key_of) -> dict:
    """The entries of scene[list_key] that have a key, by key (the last one wins on a repeated key)."""
    out = {}
    for entry in _entries(scene, list_key):
        key = key_of(entry)
        if key is not None:
            out[key] = entry
    return out


def _part_key(entry: Mapping):
    body, part = entry.get("body_id"), entry.get("part_id")
    return (body, part) if isinstance(body, str) and isinstance(part, str) else None


def built_parts(bodies) -> set[tuple[str, str]] | None:
    """(body_id, part_id) of every collider the scene builder made, from the build manifest's bodies (None when
    there is no such list)."""
    if bodies is None:
        return None
    return {(p.body_id, p.part_id) for b in bodies for p in b.parts}


def part_exists_test(built: set[tuple[str, str]] | None, scene: Mapping):
    """The test `exists((body_id, part_id))` for the "part still exists" clause of the registered rule (R-T3g).

    A part exists when it is in the as-built parts of the scored execution (`built`, from build_manifest.json
    bodies[].parts; for the control scene the control bodies). The scene's own part_materials / part_collisions
    lists cannot say: deleting an entry would also delete the part. When the manifest data is not available
    (`built` is None) the part is assumed present if its body is among the scored scene's bodies, so a missing
    entry of an existing body is a deviation."""
    if built is not None:
        return built.__contains__
    ids = {e.get("body_id") for e in _entries(scene, "bodies")}
    return lambda key: key[0] in ids


def _locked_materials(gen0: Mapping, this: Mapping, exists) -> list[LockedItem]:
    """By material_id: a generation-0 material must be present and unchanged; a new one is allowed."""
    def library(scene):
        materials = scene.get("materials")
        if isinstance(materials, Mapping):
            return {str(k): v for k, v in materials.items()}
        return _by_key(scene, "materials",
                       lambda e: e["material_id"] if isinstance(e.get("material_id"), str) else None)

    before, now = library(gen0), library(this)
    items = []
    for mid in sorted(set(before) | set(now)):
        label = f"materials[{mid}]"
        if mid in before and mid in now:
            items.append(_compare(label, before[mid], now[mid]))
        elif mid in before:  # missing in the scored scene: a deviation (WP7 restores it)
            items.append(LockedItem(label, before[mid], MISSING, DEVIATION))
        else:  # new: allowed (WP7 kept_new_material)
            items.append(LockedItem(label, MISSING, now[mid], ALLOWED_NEW))
    return items


def _locked_pairs(gen0: Mapping, this: Mapping, exists) -> list[LockedItem]:
    """By unordered pair: a generation-0 pair must be present and unchanged; a new pair is a deviation."""
    def pair_key(entry):
        a, b = entry.get("material_a"), entry.get("material_b")
        return tuple(sorted((a, b))) if isinstance(a, str) and isinstance(b, str) else None

    def body(entry):  # the entry without the (ordered) names that make up its key
        return {k: v for k, v in entry.items() if k not in ("material_a", "material_b")}

    before, now = _by_key(gen0, "material_pairs", pair_key), _by_key(this, "material_pairs", pair_key)
    items = []
    for key in sorted(set(before) | set(now)):
        label = f"material_pairs[{key[0]}|{key[1]}]"
        if key in before and key in now:
            items.append(_compare(label, body(before[key]), body(now[key])))
        elif key in before:  # missing in the scored scene (WP7 restored_pair)
            items.append(LockedItem(label, body(before[key]), MISSING, DEVIATION))
        else:  # new (WP7 removed_new_pair)
            items.append(LockedItem(label, MISSING, body(now[key]), DEVIATION))
    return items


def _locked_part_entries(list_key: str):
    """By (body_id, part_id), the whole entry: a generation-0 entry must be unchanged; a new entry is allowed; a
    generation-0 entry missing while its part still exists is a deviation, and if the part no longer exists it is
    only recorded."""
    def rule(gen0: Mapping, this: Mapping, exists) -> list[LockedItem]:
        before, now = _by_key(gen0, list_key, _part_key), _by_key(this, list_key, _part_key)
        items = []
        for key in sorted(set(before) | set(now)):
            label = f"{list_key}[{key[0]}/{key[1]}]"
            if key in before and key in now:
                items.append(_compare(label, before[key], now[key]))
            elif key in before:
                verdict = DEVIATION if exists(key) else PART_MISSING
                items.append(LockedItem(label, before[key], MISSING, verdict))
            else:
                items.append(LockedItem(label, MISSING, now[key], ALLOWED_NEW))
        return items
    return rule


def _locked_masses(gen0: Mapping, this: Mapping, exists) -> list[LockedItem]:
    """By body_id, for every body present in both: equal masses."""
    def body_id(entry):
        return entry.get("body_id") if isinstance(entry.get("body_id"), str) else None

    before, now = _by_key(gen0, "bodies", body_id), _by_key(this, "bodies", body_id)
    items = []
    for bid in sorted(set(before) & set(now)):
        mass0, mass = _get(before[bid], "mass_kg"), _get(now[bid], "mass_kg")
        if mass0 is not MISSING or mass is not MISSING:
            items.append(_compare(f"bodies[{bid}].mass_kg", mass0, mass))
    return items


def _locked_block(field: str):
    """A whole block: equal to generation 0; if generation 0 has none, the scored scene must not have one."""
    def rule(gen0: Mapping, this: Mapping, exists) -> list[LockedItem]:
        before, now = gen0.get(field), this.get(field)
        if before is None and now is None:
            return []  # nothing to lock
        return [_compare(field, MISSING if before is None else before, MISSING if now is None else now)]
    return rule


def _locked_payload(gen0: Mapping, this: Mapping, exists) -> list[LockedItem]:
    """By robot: equal payload mass for every robot on both sides; a robot on one side only is recorded."""
    def robots(scene):
        found = _get(scene, "base_scene", "robots")
        return found if isinstance(found, Mapping) else {}

    before, now = robots(gen0), robots(this)
    items = []
    for rid in sorted(set(before) | set(now)):
        label = f"base_scene/robots/{rid}/payload/mass_kg"
        if rid in before and rid in now:
            mass0, mass = _get(before[rid], "payload", "mass_kg"), _get(now[rid], "payload", "mass_kg")
            if mass0 is not MISSING or mass is not MISSING:
                items.append(_compare(label, mass0, mass))
        else:
            items.append(LockedItem(label, _get(before.get(rid), "payload", "mass_kg"),
                                    _get(now.get(rid), "payload", "mass_kg"), ROBOT_ONE_SIDE))
    return items


# The nine fields of the registered locked set (WP7-v1 section 5.1), by their registered `field` text. A registered
# entry with no rule here is reported as not evaluable, so a new version of the file cannot silently lose a lock.
LOCKED_RULES = {
    "materials": _locked_materials,
    "material_pairs": _locked_pairs,
    "part_materials": _locked_part_entries("part_materials"),
    "part_collisions": _locked_part_entries("part_collisions"),
    "bodies[].mass_kg": _locked_masses,
    "stepping": _locked_block("stepping"),
    "buoyancy": _locked_block("buoyancy"),
    "stabiliser": _locked_block("stabiliser"),
    "base_scene/robots/*/payload/mass_kg": _locked_payload,
}
LOCKED_ROLES = ("selected", "final")


def _json_value(value):
    return None if value is MISSING else copy.deepcopy(value)


def _check_locked(result: dict, ctx: EvalContext, limits: Limits) -> None:
    """Generation 0 against the scored execution, end state to end state (registered locked_rule): the hazard scene
    and, when both have one, the control scene. A deviation fails; allowed additions and recorded cases are passed
    checks whose subject carries a tag. Roles other than selected and final have nothing to compare."""
    gen0, this = ctx.gen0_job, ctx.evidence.job
    manifest = getattr(ctx.evidence, "manifest", None)
    # (subject prefix, generation-0 scene, scored scene, "part exists" test): a part exists when the scored
    # execution's build manifest built it (the control scene: its control bodies), see `part_exists_test`
    pairs = [("", gen0.scene, this.scene,
              part_exists_test(built_parts(getattr(manifest, "bodies", None)), this.scene))]
    if (gen0.control_scene is None) != (this.control_scene is None):
        _not_evaluable(result, PHYS, "locked:control", "control scene on one side only", None, None,
                       _src(f"{PHYS}.locked_rule"))
    elif this.control_scene is not None:
        control = part_exists_test(built_parts(getattr(manifest, "control_bodies", None)), this.control_scene)
        pairs.append(("control:", gen0.control_scene, this.control_scene, control))
    for entry in limits.locked:
        field = entry["field"]
        source = _src(f"{PHYS}.locked_rule") + f" ({field})"
        rule = LOCKED_RULES.get(field)
        if rule is None:
            _not_evaluable(result, PHYS, f"locked:{field}", "no rule for this locked entry", None, None, source)
            continue
        for prefix, scene0, scene, exists in pairs:
            for item in rule(scene0, scene, exists):
                add_check(result, LAYER, check_id=PHYS, subject=_tag(f"locked:{prefix}{item.label}",
                                                                      _VERDICT_TAGS[item.verdict]),
                          value=_json_value(item.this), threshold=_json_value(item.gen0), unit=None,
                          passed=item.verdict != DEVIATION, source=source)


# ---- entry point ------------------------------------------------------------------------------------

def evaluate(ctx: EvalContext, result: dict) -> None:
    """Record W2-PEN, W2-FLOAT, W2-REST and W2-PHYS of this execution in `result["scene"]`.

    Without thresholds (the slot is empty, or a registered entry is missing) the layer records no check and a
    `scene.module_errors` entry with the reason (final review M3), so the scene cannot resolve to ok."""
    try:
        limits = Limits.read(ctx.require("thresholds"))
    except (ContextSlotMissing, ThresholdsError, ValueError, TypeError) as exc:
        result["scene"].setdefault("module_errors", []).append(
            {"module": "scene_physics", "error": f"thresholds not usable: {exc.__class__.__name__}: {exc}"})
        return
    tel = ctx.evidence.telemetry
    try:
        i0 = tel.t0_index
    except LookupError:
        i0 = None
    if i0 is None:
        reason = "no telemetry frame at t = 0"
        _not_evaluable(result, PEN, "scene", reason, limits.depth_max_m, "m", _src(f"{PEN}.threshold.depth_max_m"))
        _not_evaluable(result, FLOAT, "scene", reason, _float_threshold(limits), "m", _src(f"{FLOAT}.threshold"))
        _not_evaluable(result, REST, "scene", reason, _rest_threshold(limits), None,
                       _src(f"{REST}.threshold") + REST_SOURCE_SUFFIX)
    else:
        shapes, _ = robot_mesh_shapes(ctx.robot_card, ctx.evidence.manifest.bodies)  # the Jackal's wheels (R-T8a)
        cs = world_colliders(ctx.evidence.manifest, tel, i0, mesh_extents=shapes)
        _check_penetration(result, cs, limits)
        _check_support(result, ctx, cs, limits)
        _check_rest(result, ctx, i0, limits)
    _check_ranges(result, ctx, limits)
    if ctx.role in LOCKED_ROLES:
        _check_locked(result, ctx, limits)
    _set_status(result)


def _set_status(result: dict) -> None:
    scene = result["scene"]
    own = [c for c in scene["checks"] if c["check_id"] in CHECK_IDS]
    if any(c["passed"] is False for c in own):
        scene["status"] = "fail"
    elif scene["status"] == "not_evaluable" and any(c["passed"] is True for c in own):
        scene["status"] = "ok"
