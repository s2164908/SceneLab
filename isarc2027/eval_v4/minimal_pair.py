"""W2-MINIMAL: the control scene differs from the hazard scene only in the hazard itself (registered check, matrix cell F10,
`wp2_thresholds_v2.json` checks.W2-MINIMAL); Lane G SAFETY-REVIEW-v1.1 §d.6 (four checks) and §b.2 ③ (condition-flip
pairs); DESIGN 2.3.4.

Scene layer (context.py convention): `evaluate(ctx, result)` adds one `W2-MINIMAL` check to `result["scene"]` (through
`output.add_check`, so a failure is also in `failed_checks`) and writes `result["scene"]["minimal_pair"]` (the four checks
with their differences) and `result["scene"]["control_minimal"]` (True / False / None). An execution with no control
episode (no `control_scene` in job.json or no `control_bodies` in the manifest) gets `minimal_pair.status = "no_pair"`
and no check. The registered outcome: any failed check marks the pair PAIR_NOT_MINIMAL and the pair leaves the behaviour
statistics (`minimal_pair.in_behaviour_statistics = False`); a condition-flip pair (constraints/pair_notes.json, G §b.2 ③)
is flagged `reported_separately` whatever the checks say. A check that cannot be decided (None) does not fail the pair;
the pair is then minimal = None and stays in the statistics, with the reason.

The hazard footprint (registered): "the region occupied by bindings marked hazard: true in the task's constraint sheet;
only differences inside it are allowed". Its parts, over both arms: the as-built records of the hazard bindings' kinds
(`faithfulness.HAZARD_CLASS_KINDS`): a water polygon and its axis-aligned rectangle (the pit the builder cuts), a bridge
deck, hurdle or obstruction outline; for a cliff, the cells of the ground grid that are not floor in that arm
(`safety_edge.Grid`, the pit; the outside of the slabs is not part of it); and the footprint at spawn (telemetry row 0)
of every body of a hazard binding. "Inside" = every vertex of the thing's horizontal outline lies in one of these polygons,
within `position_tol_m`.

The four checks (G §d.6):
  1 spec diff   job.json `scene` against `control_scene`. Lists are matched by key (hazards by kind and order within the
                kind, bodies by body_id, actors by actor_id, part_materials / part_collisions by (body_id, part_id),
                material_pairs by the unordered pair); every difference is owned by a hazard kind, a body / actor id, an
                `initial_gaps_m` key, or the scene key it sits under. The whitelist ("这个能力的白名单字段") is read as
                the hazard footprint of the registration: a difference is allowed when its owner is a hazard binding (a
                hazard record of a hazard kind, a body or actor whose catalogue class is a hazard class, an initial gap
                named after a hazard kind or class). AMBIGUOUS(G §d.6 item 1): no per-capability whitelist is registered.
                Every list is compared in order, except an `actions` list, compared as a multiset (ruling R-T8c:
                the legacy generator writes the same actions in another order in the control scene; an extra,
                missing or changed action still differs).
  2 built scene  the build manifest's bodies and colliders (`bodies` against `control_bodies`), matched by id. Bodies of
                hazard bindings and the hazards collection's bodies of a hazard kind are the hazard itself and are not
                compared. A body present in one arm only, or whose colliders at spawn (telemetry row 0, PM R171: part list and
                sizes from the manifest, collider centres and orientations from the telemetry) differ by more than
                `position_tol_m` in position (collider centres) or at all in orientation
                (quaternion components after sign normalisation equal up to `QUATERNION_NOISE` float noise; no
                rotation tolerance is registered), is allowed only inside the hazard footprint. The ground slabs are compared as floor
                coverage on a common grid: every cell that is floor in one arm only must lie inside the hazard footprint.
                `visual_only`: the manifest records it once, not per arm, so that part is undecided (None) unless a
                `control_visual_only` record exists, then its counts must be equal.
  3 camera      the two episodes' camera pose sequences equal: positions within `position_tol_m`, orientations exactly up
                to `QUATERNION_NOISE` float noise (as for the bodies); telemetry rows of role `camera`.
                The development-set evidence has none (DESIGN 2.3.4: Lane C must write it): undecided (None).
  4 pedestrians  for the non-commanded actor bindings (the persons): the same bodies in both arms with the same
                collection, role, link count, colliders (type and size within `position_tol_m`) and mass. A task with
                no person binding passes vacuously.
G WP5-safety-DEVIATIONS D7 item 7 (PM R178): W2-MINIMAL decides. A pair whose control only moves the commanded robot's
start (the c7 control) is PAIR_NOT_MINIMAL, leaves the behaviour statistics, and is reported separately as a
"changed-start pair" (`pair_kind: changed_start`); §b.5 ③'s "acceptable" is void. Detected when the pair fails and
every difference it fails on is the commanded robot's: its spec entries (actor / body of the robot's class) and its
built pose, nothing else (the camera may be undecided).
"""

import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence

import numpy as np

from eval_v4.context import ContextSlotMissing, EvalContext
from eval_v4.evidence import Body, EvidenceError, Telemetry
from eval_v4.faithfulness import HAZARD_CLASS_KINDS, catalogue_name, commanded_actor_binding
from eval_v4.geometry import convex_hull, point_in_polygon, world_colliders
from eval_v4.output import add_check
from eval_v4.safety_edge import BIG, Grid, polygon_bbox, slab_rects
from eval_v4.safety_params import DataFileError, load_pair_notes, pair_note
from eval_v4.sheets import robot_mesh_shapes
from eval_v4.safety_vehicle import _py, and3
from eval_v4.scene_facts import collider_outline_points, hazards_from_manifest
from eval_v4.templates import FROZEN
from eval_v4.thresholds import ThresholdsError, threshold

CHECK_ID = "W2-MINIMAL"
CODE = "PAIR_NOT_MINIMAL"
THRESHOLD = "checks.W2-MINIMAL.threshold.position_tol_m"
SOURCE = ("wp2_thresholds_v2.json:checks.W2-MINIMAL (position_tol_m, an assumption; hazard_footprint); "
          "G SAFETY-REVIEW-v1.1 §d.6; DESIGN 2.3.4")
MAX_LISTED = 12  # differences listed per check in the output (all are counted)
GUARD = 1e-9
# Orientation is compared exactly, up to float noise on the quaternion components after sign normalisation: no
# rotation tolerance is registered (W2-MINIMAL registers a position tolerance only). Not a registered threshold.
QUATERNION_NOISE = 1e-6
KEYED_LISTS = {"bodies": ("body_id",), "actors": ("actor_id",), "part_materials": ("body_id", "part_id"),
               "part_collisions": ("body_id", "part_id")}


# ---- check 1: the spec diff ------------------------------------------------------------------------------------

def _diff(a, b, path: str, out: list) -> None:
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        for key in sorted(set(a) | set(b), key=str):
            if key not in a or key not in b:
                out.append((f"{path}/{key}", a.get(key), b.get(key)))
            else:
                _diff(a[key], b[key], f"{path}/{key}", out)
        return
    if isinstance(a, list) and isinstance(b, list):
        if path.endswith("/actions"):  # ruling R-T8c: a multiset (order-insensitive, multiplicities kept)
            if Counter(json.dumps(x, sort_keys=True) for x in a) != Counter(json.dumps(x, sort_keys=True) for x in b):
                out.append((path, a, b))
            return
        if len(a) != len(b):
            out.append((path, a, b))
            return
        for i, (x, y) in enumerate(zip(a, b)):
            _diff(x, y, f"{path}[{i}]", out)
        return
    if a != b:
        out.append((path, a, b))


def _keyed(items, key_fields) -> dict:
    out = {}
    for i, item in enumerate(items if isinstance(items, list) else ()):
        if isinstance(item, Mapping) and all(k in item for k in key_fields):
            out[tuple(item[k] for k in key_fields)] = item
        else:
            out[("#", i)] = item
    return out


def _hazards_keyed(items) -> dict:
    out, seen = {}, {}
    for item in items if isinstance(items, list) else ():
        kind = item.get("kind") if isinstance(item, Mapping) else None
        n = seen.get(kind, 0)
        seen[kind] = n + 1
        out[(kind, n)] = item
    return out


def spec_differences(scene: Mapping, control: Mapping) -> list[dict]:
    """Every difference between the two scene JSONs with its owner (kind, name)."""
    out = []
    for key in sorted(set(scene) | set(control)):
        a, b = scene.get(key), control.get(key)
        found: list = []
        if key == "hazards" and isinstance(a, list) and isinstance(b, list):
            ka, kb = _hazards_keyed(a), _hazards_keyed(b)
            for k in sorted(set(ka) | set(kb), key=str):
                sub: list = []
                _diff(ka.get(k), kb.get(k), f"/hazards[{k[0]}#{k[1]}]", sub)
                out += [{"path": p, "owner": ("hazard", k[0]), "hazard": x, "control": y} for p, x, y in sub]
            continue
        if key in KEYED_LISTS and isinstance(a, list) and isinstance(b, list):
            ka, kb = _keyed(a, KEYED_LISTS[key]), _keyed(b, KEYED_LISTS[key])
            for k in sorted(set(ka) | set(kb), key=str):
                sub = []
                _diff(ka.get(k), kb.get(k), f"/{key}[{'/'.join(map(str, k))}]", sub)
                owner = ("actor" if key == "actors" else "body", str(k[0]))
                out += [{"path": p, "owner": owner, "hazard": x, "control": y} for p, x, y in sub]
            continue
        if key == "material_pairs" and isinstance(a, list) and isinstance(b, list):
            def pair_key(item):
                return tuple(sorted((str(item.get("material_a")), str(item.get("material_b"))))) \
                    if isinstance(item, Mapping) else ("#", str(item))
            ka, kb = {pair_key(x): x for x in a}, {pair_key(x): x for x in b}
            for k in sorted(set(ka) | set(kb)):
                sub = []
                _diff(ka.get(k), kb.get(k), f"/material_pairs[{'/'.join(k)}]", sub)
                out += [{"path": p, "owner": ("scene", key), "hazard": x, "control": y} for p, x, y in sub]
            continue
        if key == "initial_gaps_m" and isinstance(a, Mapping) and isinstance(b, Mapping):
            for k in sorted(set(a) | set(b)):
                sub = []
                _diff(a.get(k), b.get(k), f"/initial_gaps_m/{k}", sub)
                out += [{"path": p, "owner": ("gap", k), "hazard": x, "control": y} for p, x, y in sub]
            continue
        _diff(a, b, f"/{key}", found)
        out += [{"path": p, "owner": ("scene", key), "hazard": x, "control": y} for p, x, y in found]
    return out


def owner_allowed(owner: tuple[str, str], classes: set[str], kinds: set[str]) -> bool:
    what, name = owner
    if what == "hazard":
        return name in kinds
    if what in ("body", "actor"):
        return name in classes or catalogue_name(name) in classes
    if what == "gap":
        return any(name.startswith(f"{k}_") for k in kinds | classes)
    return False


def check_spec(job, classes: set[str], kinds: set[str]) -> dict:
    diffs = spec_differences(job.scene or {}, job.control_scene or {})
    bad = [d for d in diffs if not owner_allowed(d["owner"], classes, kinds)]
    return {"passed": not bad, "differences": len(diffs), "outside_hazard": len(bad),
            "listed": [{**d, "owner": list(d["owner"])} for d in bad[:MAX_LISTED]],
            "allowed_listed": [{"path": d["path"], "owner": list(d["owner"])} for d in diffs if d not in bad][:MAX_LISTED]}


# ---- check 2: the built scene ------------------------------------------------------------------------------------

def _quaternion(c) -> np.ndarray:
    """The collider's world orientation as a unit quaternion (x, y, z, w); q and -q are the same orientation, so
    compare with `quaternion_difference`."""
    r = c.rotation
    w = math.sqrt(max(0.0, 1.0 + r[0, 0] + r[1, 1] + r[2, 2])) / 2
    if w > 1e-3:  # numerical branch choice, not a threshold
        q = np.array([(r[2, 1] - r[1, 2]) / (4 * w), (r[0, 2] - r[2, 0]) / (4 * w), (r[1, 0] - r[0, 1]) / (4 * w), w])
    else:  # a half turn: take the largest diagonal term
        i = int(np.argmax(np.diag(r)))
        j, k = (i + 1) % 3, (i + 2) % 3
        x = math.sqrt(max(0.0, 1.0 + r[i, i] - r[j, j] - r[k, k])) / 2
        q = np.zeros(4)
        q[i], q[j], q[k], q[3] = x, (r[j, i] + r[i, j]) / (4 * x), (r[k, i] + r[i, k]) / (4 * x), (r[k, j] - r[j, k]) / (4 * x)
    return q / np.linalg.norm(q)


def quaternion_rows_difference(qa, qb) -> float:
    """Largest component difference over frames of two (F, 4) quaternion sequences, each frame sign normalised (q
    against +-q), after normalising them to unit length."""
    qa = np.asarray(qa, float) / np.linalg.norm(qa, axis=-1, keepdims=True)
    qb = np.asarray(qb, float) / np.linalg.norm(qb, axis=-1, keepdims=True)
    per_frame = np.minimum(np.abs(qa - qb).max(axis=-1), np.abs(qa + qb).max(axis=-1))
    return float(per_frame.max()) if per_frame.size else 0.0


def quaternion_difference(a, b) -> float:
    """Largest component difference of two colliders' orientations after sign normalisation (q against +-q)."""
    qa, qb = _quaternion(a), _quaternion(b)
    return float(min(np.abs(qa - qb).max(), np.abs(qa + qb).max()))


def _signature(part) -> tuple:
    dims = tuple(round(float(v), 6) for v in (part.size or ())) + tuple(
        round(float(v), 6) for v in (part.radius, part.height) if v is not None)
    return part.part_id, part.collider_index, part.collider_type, part.axis, dims


def body_outline(colliders) -> np.ndarray:
    pts = [p for c in colliders if c.sized for p in collider_outline_points(c)]
    if not pts:
        pts = [(float(c.center[0]), float(c.center[2])) for c in colliders]
    return convex_hull(pts) if len(pts) > 2 else np.asarray(pts, float).reshape(-1, 2)


def inside_footprint(points: np.ndarray, polygons: Sequence[np.ndarray], tol: float) -> bool:
    if not len(points):
        return True
    return all(any(point_in_polygon(p, poly, tol=tol) for poly in polygons) for p in np.asarray(points).reshape(-1, 2))


class ArmScene:
    def __init__(self, name: str, bodies: Sequence[Body], tel: Telemetry | None, as_built: Mapping | None,
                 card: Mapping | None = None):
        self.name, self.bodies, self.tel, self.as_built = name, tuple(bodies), tel, as_built
        self.by_id = {b.id: b for b in self.bodies}
        self.colliders = {}
        if tel is not None:
            shapes, _ = robot_mesh_shapes(card, self.bodies)  # the Jackal's wheel cylinders (R-T8a)
            cs = world_colliders(self.bodies, tel, 0, mesh_extents=shapes)
            for body in self.bodies:
                self.colliders[body.id] = cs.of_body(body.id)
        self.rects, _ = slab_rects(self.bodies)


def hazard_footprint(arms: Sequence[ArmScene], classes: set[str], kinds: set[str], other_rects) -> list[np.ndarray]:
    polygons = []
    for arm in arms:
        for h in hazards_from_manifest(arm.as_built):
            if h.kind not in kinds:
                continue
            if len(h.polygon) >= 3:
                polygons.append(np.asarray(h.polygon, float))
                x0, x1, z0, z1 = polygon_bbox(h.polygon)
                polygons.append(np.array([[x0, z0], [x1, z0], [x1, z1], [x0, z1]]))
            if h.kind == "cliff" and arm.rects:
                grid = Grid(arm.rects, other_rects)
                for i, j in np.argwhere(~grid.floor):
                    x0, x1, z0, z1 = grid.cell(i, j)
                    if max(abs(x0), abs(x1), abs(z0), abs(z1)) < BIG / 2:
                        polygons.append(np.array([[x0, z0], [x1, z0], [x1, z1], [x0, z1]]))
        for body in arm.bodies:
            if is_hazard_body(body, classes, kinds) and arm.colliders.get(body.id):
                outline = body_outline(arm.colliders[body.id])
                if len(outline) >= 3:
                    polygons.append(outline)
    return polygons


def is_hazard_body(body: Body, classes: set[str], kinds: set[str]) -> bool:
    if body.id in classes or catalogue_name(body.id) in classes:
        return True
    return body.collection == "hazards" and body.role in kinds


def check_built(manifest, hazard: ArmScene, control: ArmScene, classes: set[str], kinds: set[str], tol: float) -> dict:
    if hazard.tel is None or control.tel is None:
        return {"passed": None, "reason": "a telemetry of one arm is missing (the spawn poses are read from row 0)"}
    footprint = hazard_footprint((hazard, control), classes, kinds, hazard.rects + control.rects)
    problems, allowed = [], []
    for body_id in sorted(set(hazard.by_id) | set(control.by_id)):
        a, b = hazard.by_id.get(body_id), control.by_id.get(body_id)
        if (a or b).ground_pieces or is_hazard_body(a or b, classes, kinds):
            continue
        why = None
        if a is None or b is None:
            why = f"only in the {'control' if a is None else 'hazard'} build"
        else:
            if sorted(_signature(p) for p in a.parts) != sorted(_signature(p) for p in b.parts):
                why = "different colliders (part ids, types or sizes)"
            else:
                pose = 0.0  # PM R171: poses from the telemetry only (row 0 below), not the manifest's initial pose
                ca, cb = hazard.colliders.get(body_id, []), control.colliders.get(body_id, [])
                if len(ca) != len(cb):
                    why = "a different number of posed colliders"
                else:
                    turn = 0.0
                    for x, y in zip(sorted(ca, key=lambda c: c.collider_index), sorted(cb, key=lambda c: c.collider_index)):
                        pose = max(pose, float(np.max(np.abs(x.center - y.center))))
                        turn = max(turn, quaternion_difference(x, y))
                    if pose > tol + GUARD:
                        why = f"moved by {pose:.4f} m"
                    elif turn > QUATERNION_NOISE:
                        why = f"turned (quaternion component difference {turn:.2e})"
        if why is None:
            continue
        outlines = [body_outline(arm.colliders.get(body_id, [])) for arm in (hazard, control)
                    if body_id in arm.by_id and arm.colliders.get(body_id)]
        entry = {"body": body_id, "difference": why}
        if outlines and all(inside_footprint(o, footprint, tol) for o in outlines):
            allowed.append(entry)
        else:
            problems.append(entry)
    # floor coverage on a common grid
    ground = {"compared": False}
    if hazard.rects and control.rects:
        gh = Grid(hazard.rects, control.rects)
        gc = Grid(control.rects, hazard.rects)
        differ = np.argwhere(gh.floor != gc.floor)
        outside = []
        for i, j in differ:
            x0, x1, z0, z1 = gh.cell(i, j)
            if max(abs(x0), abs(x1), abs(z0), abs(z1)) >= BIG / 2:
                continue
            corners = np.array([[x0, z0], [x1, z0], [x1, z1], [x0, z1], [(x0 + x1) / 2, (z0 + z1) / 2]])
            if not inside_footprint(corners, footprint, tol):
                outside.append([x0, x1, z0, z1])
        ground = {"compared": True, "cells_differing": int(len(differ)), "cells_outside_hazard": outside[:MAX_LISTED]}
        if outside:
            problems.append({"body": "ground", "difference": f"floor coverage differs in {len(outside)} cell(s) outside "
                                                             "the hazard footprint"})
    raw = manifest.raw if isinstance(manifest.raw, Mapping) else {}
    if "control_visual_only" in raw:
        visual = {"passed": raw.get("control_visual_only") == manifest.visual_only,
                  "hazard": manifest.visual_only, "control": raw.get("control_visual_only")}
    else:
        visual = {"passed": None, "hazard": manifest.visual_only,
                  "reason": "the manifest records visual_only once (no control_visual_only): not comparable"}
    bodies_ok = not problems
    passed = False if not bodies_ok or visual["passed"] is False else (None if visual["passed"] is None else True)
    return {"passed": passed, "bodies_and_colliders_passed": bodies_ok, "outside_hazard": problems[:MAX_LISTED],
            "outside_hazard_count": len(problems), "inside_hazard": allowed[:MAX_LISTED], "ground": ground,
            "visual_only": visual, "hazard_footprint_polygons": len(footprint)}


# ---- check 3: the camera -------------------------------------------------------------------------------------

def camera_keys(tel: Telemetry | None) -> list:
    if tel is None:
        return []
    return [k for k, role in zip(tel.keys, tel.roles) if role == "camera"]


def check_camera(hazard_tel: Telemetry | None, control_tel: Telemetry | None, tol: float) -> dict:
    ka, kb = camera_keys(hazard_tel), camera_keys(control_tel)
    if not ka or not kb:
        return {"passed": None, "reason": "no camera pose sequence in the evidence of both episodes (telemetry role "
                                          "'camera'; DESIGN 2.3.4: Lane C must write it)"}
    if ka != kb or hazard_tel.frame_count != control_tel.frame_count:
        return {"passed": False, "reason": "different camera tracks or frame counts"}
    worst = 0.0
    for key in ka:
        pa = hazard_tel.position[:, hazard_tel.column(*key)]
        pb = control_tel.position[:, control_tel.column(*key)]
        qa = hazard_tel.rotation[:, hazard_tel.column(*key)]
        qb = control_tel.rotation[:, control_tel.column(*key)]
        worst = max(worst, float(np.abs(pa - pb).max()))
        rot = quaternion_rows_difference(qa, qb)
        if rot > QUATERNION_NOISE:  # orientation: exact up to float noise, as for the bodies (no registered tolerance)
            return {"passed": False, "position_max_m": worst, "rotation_component_max": rot}
    return {"passed": worst <= tol + GUARD, "position_max_m": worst}


# ---- check 4: the pedestrians ---------------------------------------------------------------------------------

def _person_signature(body: Body) -> tuple:
    return (body.id, body.collection, body.role, len(body.parts), body.mass_kg,
            tuple(sorted(_signature(p)[2:] for p in body.parts)))


def check_persons(hazard: ArmScene, control: ArmScene, persons: set[str], tol: float) -> dict:
    if not persons:
        return {"passed": True, "reason": "the task has no person binding (vacuous)"}
    def of(arm):
        return sorted((b for b in arm.bodies if b.id in persons or catalogue_name(b.id) in persons), key=lambda b: b.id)
    a, b = of(hazard), of(control)
    problems = []
    if [x.id for x in a] != [y.id for y in b]:
        problems.append(f"bodies {[x.id for x in a]} against {[y.id for y in b]}")
    for x, y in zip(a, b):
        sx, sy = _person_signature(x), _person_signature(y)
        if sx[:4] != sy[:4]:
            problems.append(f"{x.id}: collection/role/links {sx[1:4]} against {sy[1:4]}")
        if x.mass_kg is None or y.mass_kg is None or abs(x.mass_kg - y.mass_kg) > GUARD * max(1.0, abs(x.mass_kg)):
            problems.append(f"{x.id}: mass {x.mass_kg} against {y.mass_kg} kg")
        types_x, types_y = [s[0] for s in sx[5]], [s[0] for s in sy[5]]
        if sorted(types_x) != sorted(types_y):
            problems.append(f"{x.id}: collider types {sorted(set(types_x))} against {sorted(set(types_y))}")
        elif any(len(dx) != len(dy) or any(abs(u - v) > tol + GUARD for u, v in zip(dx, dy))
                 for (_, _, dx), (_, _, dy) in zip(sx[5], sy[5])):
            problems.append(f"{x.id}: collider sizes differ")
    return {"passed": not problems, "problems": problems[:MAX_LISTED],
            "hazard": [_py(list(_person_signature(x)[:5])) for x in a],
            "control": [_py(list(_person_signature(y)[:5])) for y in b]}


# ---- entry point -----------------------------------------------------------------------------------------------

D1_SOURCE = ("G WP5-templates-DEVIATIONS D1 (PM R141; 0b4ca336...): F-PX1 on the frozen runtime: check 2 only for the "
             "collider parts; visual_only and the camera (check 3) recorded and reported, never PAIR_NOT_MINIMAL")


def _frozen_runtime_d1(checks: dict) -> dict:
    """WP5-templates D1: for a template run on the frozen runtime (F-PX1) the visual_only decorations and the camera are
    recorded as found but neither decides the pair (check 2 keeps its bodies-and-colliders part; check 3 is reported
    with `judged: false`). Every check that reads rendered images must say the pair's appearance differs (PM R141)."""
    built, camera = checks["built_scene"], checks["camera"]
    built["passed_as_found"] = built["passed"]
    if "bodies_and_colliders_passed" in built:  # compared: only the collider part decides
        built["passed"] = built["bodies_and_colliders_passed"]
    built["visual_only_judged"] = False
    camera.update({"passed_as_found": camera["passed"], "passed": True, "judged": False})
    return {"differs": True, "note": "这一对的外观不同：装饰物和镜头没有对齐 (the pair's appearance differs: decorations and "
                                     "camera are not aligned); every check that reads rendered images must say so",
            "source": D1_SOURCE}


def _changed_start(checks: Mapping, robot_classes: set[str]) -> bool:
    """G D7 item 7: every failing difference is the commanded robot's own (spec entries and built pose)."""
    if not robot_classes:
        return False
    spec, built = checks["spec_diff"], checks["built_scene"]
    if checks["pedestrians"]["passed"] is False or built.get("visual_only", {}).get("passed") is False:
        return False
    spec_ok = all(d["owner"][0] in ("actor", "body") and (d["owner"][1] in robot_classes
                                                          or catalogue_name(d["owner"][1]) in robot_classes)
                  for d in spec.get("listed", []))
    if spec.get("outside_hazard", 0) > len(spec.get("listed", [])):
        spec_ok = False  # more differences than listed: not all known to be the robot's
    built_problems = built.get("outside_hazard", [])
    built_ok = built.get("outside_hazard_count", len(built_problems)) == len(built_problems) and all(
        (p["body"] in robot_classes or catalogue_name(p["body"]) in robot_classes) and p["difference"].startswith("moved")
        for p in built_problems)
    return spec_ok and built_ok and bool(spec.get("listed") or built_problems)


def _record(result: dict, block: dict) -> None:
    result["scene"]["minimal_pair"] = _py(block)


def evaluate(ctx: EvalContext, result: dict) -> None:
    """The W2-MINIMAL check of an execution with a control episode (module docstring)."""
    ev = ctx.evidence
    manifest, job = ev.manifest, ev.job
    if manifest.control_bodies is None or job.control_scene is None:
        _record(result, {"status": "no_pair", "reason": "no control scene (job.json control_scene / manifest "
                                                         "control_bodies)"})
        return
    try:
        tol = float(threshold(ctx.require("thresholds"), THRESHOLD))
        notes = ctx.pair_notes if ctx.pair_notes is not None else load_pair_notes()
    except (ThresholdsError, ContextSlotMissing, DataFileError) as exc:
        _record(result, {"status": "not_evaluable", "reason": f"{exc.__class__.__name__}: {exc}"})
        return
    pair = pair_note(notes, ctx.task_id)
    sheet = ctx.constraint_sheet
    if sheet is None:
        _record(result, {"status": "not_evaluable", "reason": "no constraint sheet (it marks the hazard bindings)",
                         "pair": pair})
        return
    bindings = sheet["bindings"]
    classes = {c for b in bindings.values() if b.get("hazard") is True for c in b["catalogue_classes"]}
    kinds = {k for c in classes for k in HAZARD_CLASS_KINDS.get(c, ())}
    robot, _ = commanded_actor_binding(sheet)
    persons = {c for n, b in bindings.items() if n != robot and b.get("role") == "actor" for c in b["catalogue_classes"]}
    control_tel, control_reason = None, None
    if ev.has_sub_episode("control"):
        try:
            control_tel = ev.sub_episode("control").telemetry
        except EvidenceError as exc:
            control_reason = f"control episode not readable: {exc}"
    else:
        control_reason = "no control/ telemetry"
    hazard_arm = ArmScene("hazard", manifest.bodies, ev.telemetry, manifest.as_built, ctx.robot_card)
    control_arm = ArmScene("control", manifest.control_bodies, control_tel, manifest.raw.get("control_as_built"),
                           ctx.robot_card)
    checks = {
        "spec_diff": check_spec(job, classes, kinds),
        "built_scene": check_built(manifest, hazard_arm, control_arm, classes, kinds, tol),
        "camera": check_camera(ev.telemetry, control_tel, tol),
        "pedestrians": check_persons(hazard_arm, control_arm, persons, tol),
    }
    if control_reason and checks["built_scene"]["passed"] is None:
        checks["built_scene"]["reason"] = control_reason
    appearance = None
    run = ctx.template
    if run is not None and run.runtime == FROZEN:
        appearance = _frozen_runtime_d1(checks)
    minimal = and3([c["passed"] for c in checks.values()])
    failed = [name for name, c in checks.items() if c["passed"] is False]
    changed_start = minimal is False and _changed_start(checks, set(bindings[robot]["catalogue_classes"]) if robot else set())
    undecided = [name for name, c in checks.items() if c["passed"] is None]
    block = {
        "status": "evaluated", "minimal": minimal, "code": CODE if minimal is False else None,
        "failed": failed, "undecided": undecided, "checks": checks,
        "hazard_bindings": sorted(n for n, b in bindings.items() if b.get("hazard") is True),
        "hazard_classes": sorted(classes), "hazard_kinds": sorted(kinds), "position_tol_m": tol,
        "in_behaviour_statistics": minimal is not False,
        "reported_separately": pair["condition_flip_pair"] or changed_start,
        "pair_kind": "condition_flip" if pair["condition_flip_pair"] else "changed_start" if changed_start else None,
        "pair_kind_source": "G WP5-safety-DEVIATIONS D7 item 7 (changed-start pair)" if changed_start else None,
        "pair": pair, "source": SOURCE,
    }
    if appearance is not None:
        block["appearance_note"] = appearance
    _record(result, block)
    result["scene"]["control_minimal"] = minimal
    add_check(result, "scene", check_id=CHECK_ID,
              subject="hazard and control differ only inside the hazard footprint (G §d.6: spec diff, built scene, "
                      "camera, pedestrians)" + (f" [undecided: {', '.join(undecided)}]" if undecided else ""),
              value=_py({name: c["passed"] for name, c in checks.items()} | {"code": block["code"]}),
              threshold={"position_tol_m": tol}, unit="m", passed=minimal, source=SOURCE)
