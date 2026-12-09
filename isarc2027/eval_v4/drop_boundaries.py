"""Drop boundaries that are not declared hazard geometry: Lane G WP5-safety-DEVIATIONS D10 (PM R182; file 9d94d49b...),
edge and water families only (s5, c5, c6, c7, GE-1, I-4..I-7).

What this module computes (the rules that use it are in safety_edge.py; the pre-run scene check, D10 point 5, is here):

  walking surfaces  (point 2) the top faces of the static, non-trigger colliders of the build manifest whose object class is
                    in the constraint sheet's `drop_boundaries.walking_surface_classes`. The object class of a body is
                    the class the sheets bind it by (constraints/README.md): a hazard body (collection `hazards`) by its
                    manifest role (`bridge`), any other body by its catalogue name (`ground`). A body with
                    `ground_pieces` is its slabs (geometry.ground_surfaces); any other body its box colliders' top faces
                    (geometry.top_surfaces); a collider of another shape, or one that cannot be posed, is listed as
                    skipped. A body of a non-static role (defaults/templates.json guarded_edge.non_static_roles) or of
                    the `actors` collection is never a walking surface.
  drop              (point 2) every walking-surface boundary is sampled every `guarded_edge.sample_step_m` (0.05 m, the
                    step of D8; numerical, not a threshold), both ends included (linspace, as D8's edge_guard). At a
                    sample p of surface S the drop is measured at q = p + step * (outward normal): if another walking
                    surface whose top at q is at or above S's top at p (within LEVEL_NOISE) contains q, the drop is 0
                    (the robot steps onto it); else the drop is S's top minus the highest other top below p at q; no
                    surface under q is +inf (the scene's outside). AMBIGUOUS(D10 point 2 "竖直往下"): a surface above p
                    at q reads drop 0, not "look further down" (a step up is no fall).
  drop boundary     a sample with drop >= extensions.humanoid_edge.fall_hazard_height_m (1.8 m, safety_params.json).
  declared          (point 1) a sample within `drop_boundaries.match_tol_m` (eps, the sheet's; = defaults/safety.json
                    edge.same_edge_tol_m on the legacy sheets) of the declared hazard geometry: a declared cliff edge
                    (as_built cliff records; a declaration's edges[]), a water polygon's outline, or a usable bridge
                    deck's outline where it lies in the water polygon (the deck's sides over water, D1). Every other
                    drop-boundary sample is UNDECLARED.
  segments          consecutive undeclared samples along one surface edge form a segment (first to last sample); a lone
                    sample is a zero-length segment. A gap of one step between a drop sample and a non-drop neighbour is
                    not filled (AMBIGUOUS, D10 gives no rule; D8's "the stretch between two samples is unguarded when
                    one end is" is for guarding). Each segment is judged by D8 pointwise (templates.edge_guard, walking
                    side = the surface's side, member heights above the surface's own top): its unguarded stretches.
                    A zero-length segment (one sample) has no direction for D8's normal and is treated as unguarded
                    (the strict side, review M4).

Point 5 (`scene_check`, CLI `python -m eval_v4 check-drop-boundaries`): per arm, the declared route (the robot body's
manifest initial_root_position along its initial yaw, then job.json goal.command; safety_vehicle.route_of_command) cut at
the first point where it crosses a declared cliff edge or enters a water polygon outside every usable deck, dilated by
`drop_boundaries.robot_footprint_radius_m` (r, the sheet's), must keep >= max(d_req_h(v_cmd), humanoid_edge.stop_min_m)
(D7 item 5's window distance, safety_edge.window_distance) from every unguarded stretch of every undeclared drop
boundary. Geometry only: no telemetry, build poses (initial_position, initial_yaw_deg) as templates.check_guarded_manifest.
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from eval_v4.faithfulness import catalogue_name
from eval_v4.geometry import BOX, ground_surfaces, point_in_polygon, top_surfaces

SRC_D10 = "G WP5-safety-DEVIATIONS D10 (PM R182; file 9d94d49b...)"
SHEET_KEY = "drop_boundaries"
GUARD = 1e-9  # float noise on a comparison, not a check threshold
LEVEL_NOISE = 1e-6  # float32 noise of manifest heights when two tops are compared (numerical, not a threshold)
PROBE = 1e-6  # metres beside a boundary at which its walking side is told (numerical, not a threshold)
RING = 16  # sides of the polygon circumscribing a round footprint for the crossing test (numerical, not a threshold)
LISTED = 12


class DropBoundaryError(ValueError):
    """The D10 inputs are missing or cannot be read (the caller decides: not evaluable, or an input error)."""


# ---- the sheet's field --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class DropConfig:
    """The constraint sheet's `drop_boundaries` (D10: the walking-surface classes, eps, and r go into the sheet)."""

    classes: tuple[str, ...]
    match_tol_m: float
    robot_radius_m: float
    source: str

    @property
    def src(self) -> str:
        return f"constraint sheet drop_boundaries ({self.source})"


def config_from_sheet(sheet: Mapping | None) -> DropConfig:
    """The sheet's `drop_boundaries`; DropBoundaryError when the sheet has none (constraints.py validates its form)."""
    block = (sheet or {}).get(SHEET_KEY)
    if not isinstance(block, Mapping):
        raise DropBoundaryError("the constraint sheet has no drop_boundaries (G D10: the walking-surface classes, the "
                                "matching tolerance and the robot's footprint radius are the sheet's)")
    return DropConfig(tuple(block["walking_surface_classes"]), float(block["match_tol_m"]),
                      float(block["robot_footprint_radius_m"]), str(block["source"]))


# ---- walking surfaces ---------------------------------------------------------------------------------------------

def object_class(body) -> str:
    """The class a sheet binds a built body by: a hazard body by its manifest role, any other by its catalogue name."""
    return body.role if body.collection == "hazards" else catalogue_name(body.id)


@dataclass(frozen=True, eq=False)
class Walk:
    name: str
    body_id: str
    cls: str
    surface: object  # geometry.SupportSurface

    @property
    def polygon(self) -> np.ndarray:
        return self.surface.polygon

    def top_at(self, xz) -> float:
        return self.surface.height_at(float(xz[0]), float(xz[1]))


def walking_surfaces(bodies: Sequence, classes: Sequence[str], colliders_of: Callable, non_static_roles: Sequence[str]
                     ) -> tuple[list[Walk], list[str], list[str]]:
    """(walking surfaces, skipped colliders, bodies with colliders that are not walking surfaces (id: class)).
    `colliders_of(body)` -> (colliders, skipped reasons) poses a body's colliders (build pose or telemetry row 0)."""
    wanted, out, skipped, other = set(classes), [], [], []
    for body in bodies:
        cls = object_class(body)
        if cls not in wanted:
            if body.parts or body.ground_pieces:
                other.append(f"{body.id}: {cls}")
            continue
        if body.collection == "actors" or body.role in non_static_roles:
            skipped.append(f"{body.id}: role {body.role} is not static (never a walking surface)")
            continue
        if body.ground_pieces:
            for i, s in enumerate(ground_surfaces(body.ground_pieces)):
                out.append(Walk(f"{body.id}:ground_piece:{i}", body.id, cls, s))
            continue
        colliders, why = colliders_of(body)
        skipped += why
        for c in colliders:
            if c.shape != BOX:
                skipped.append(f"{c.body_id}/{c.part_id}#{c.collider_index}: a {c.shape} collider has no top face")
                continue
            for s in top_surfaces([c]):
                out.append(Walk(s.source, body.id, cls, s))
    return out, skipped, other


def build_pose_colliders(body) -> tuple[list, list[str]]:
    """A body's colliders at its build pose (initial_position, initial_yaw_deg; no telemetry), as
    templates._static_colliders_at_build: a collider on a child transform cannot be posed."""
    from eval_v4.geometry import part_collider
    half = math.radians(float(body.initial_yaw_deg)) / 2
    quat = (0.0, math.sin(half), 0.0, math.cos(half))
    out, skipped = [], []
    for part in body.parts:
        if part.collider_path != ".":
            skipped.append(f"{body.id}/{part.part_id}: on a child transform (no pose without telemetry)")
            continue
        c = part_collider(part, body.initial_position, quat)
        (out if c.sized else skipped).append(c if c.sized else f"{body.id}/{part.part_id}: unsized")
    return out, skipped


def telemetry_colliders(telemetry, index: int = 0) -> Callable:
    """`colliders_of` at telemetry row `index` (the run: D8's guard candidates are posed the same way)."""
    from eval_v4.geometry import world_colliders

    def colliders_of(body):
        cs = world_colliders([body], telemetry, index)
        return [c for c in cs.colliders if c.sized], [f"{s.body_id}/{s.part_id}: {s.reason}" for s in cs.skipped] + [
            f"{c.body_id}/{c.part_id}: unsized" for c in cs.colliders if not c.sized]
    return colliders_of


# ---- usable decks without telemetry (D1) ----------------------------------------------------------------------------

def build_decks(bodies: Sequence, as_built: Mapping | None) -> list:
    """The usable bridge decks at the build pose (geometry.bridge_decks without telemetry): bodies of collection `hazards`
    and role `bridge` with a box collider, unless as_built says `deck_has_collider: false`; the largest top face."""
    records = {}
    for row in (as_built or {}).get("hazards") or ():
        if isinstance(row, Mapping) and row.get("kind") == "bridge" and isinstance(row.get("id"), str):
            records[row["id"].partition(":")[2] or row["id"]] = row
    decks = []
    for body in bodies:
        if body.collection != "hazards" or body.role != "bridge":
            continue
        if records.get(body.id, {}).get("deck_has_collider") is False:
            continue
        colliders, _ = build_pose_colliders(body)
        surfaces = top_surfaces([c for c in colliders if c.shape == BOX])
        if surfaces:
            decks.append(max(surfaces, key=lambda s: float(np.ptp(s.polygon[:, 0]) * np.ptp(s.polygon[:, 1]))))
    return decks


# ---- declared hazard geometry (point 1) ----------------------------------------------------------------------------

@dataclass(frozen=True)
class Declared:
    edges: tuple  # ((a, b), ...) declared cliff edges (steps included: a cliff record of any drop)
    water: tuple  # (ring (k, 2), ...)
    decks: tuple  # (polygon (k, 2), ...) usable decks (D1)

    @property
    def segments(self) -> np.ndarray:
        segs = [np.asarray(e, float) for e in self.edges]
        for ring in self.water:
            segs += [np.array([a, b]) for a, b in zip(ring, np.roll(ring, -1, axis=0))]
        return np.asarray(segs, float).reshape(-1, 2, 2)

    def mask(self, points: np.ndarray, eps: float) -> np.ndarray:
        """Which (x, z) points lie within eps of the declared hazard geometry (module docstring)."""
        points = np.asarray(points, float).reshape(-1, 2)
        out = np.zeros(len(points), bool)
        segs = self.segments
        if len(segs):
            out |= point_seg_distance(points, segs).min(axis=1) <= eps + GUARD
        for deck in self.decks:
            ring = np.asarray(deck, float)
            sides = np.stack([ring, np.roll(ring, -1, axis=0)], axis=1)
            on = point_seg_distance(points, sides).min(axis=1) <= eps + GUARD
            for i in np.nonzero(on & ~out)[0]:
                if any(point_in_polygon(points[i], w, tol=eps) for w in self.water):
                    out[i] = True
        return out

    def describe(self) -> dict:
        return {"cliff_edges": [np.asarray(e, float).tolist() for e in self.edges],
                "water_polygons": [np.asarray(w, float).tolist() for w in self.water],
                "usable_decks": [np.asarray(d, float).tolist() for d in self.decks]}


def declared_geometry(hazards: Sequence, decks: Sequence, extra_edges: Sequence = ()) -> Declared:
    """From scene_facts.Hazard records (as_built) and deck polygons; `extra_edges` = a declaration's edges[] lines."""
    edges = [tuple(map(tuple, h.edge)) for h in hazards if h.kind == "cliff" and h.edge is not None]
    edges += [tuple(map(tuple, e)) for e in extra_edges]
    water = [np.asarray(h.polygon, float) for h in hazards if h.kind == "water" and len(h.polygon) >= 3]
    return Declared(tuple(edges), tuple(water), tuple(np.asarray(d, float) for d in decks))


# ---- segment helpers ------------------------------------------------------------------------------------------------

def point_seg_distance(points: np.ndarray, segs: np.ndarray) -> np.ndarray:
    """(P, S) distances of (P, 2) points to (S, 2, 2) segments (a zero-length segment is a point)."""
    points = np.asarray(points, float).reshape(-1, 2)
    segs = np.asarray(segs, float).reshape(-1, 2, 2)
    a, b = segs[:, 0], segs[:, 1]
    d = b - a
    dd = np.sum(d * d, axis=1)
    t = np.where(dd > GUARD, np.einsum("psk,sk->ps", points[:, None, :] - a[None], d) / np.where(dd > GUARD, dd, 1.0),
                 0.0)
    t = np.clip(t, 0.0, 1.0)
    closest = a[None] + t[..., None] * d[None]
    return np.linalg.norm(points[:, None, :] - closest, axis=2)


def in_convex(points: np.ndarray, polygon: np.ndarray, tol: float) -> np.ndarray:
    """(P,) closed inclusion (within tol of an edge counts) of points in a counter-clockwise convex polygon."""
    poly = np.asarray(polygon, float)
    points = np.asarray(points, float).reshape(-1, 2)
    out = np.ones(len(points), bool)
    for a, b in zip(poly, np.roll(poly, -1, axis=0)):
        d = b - a
        length = float(np.linalg.norm(d))
        if not length > GUARD:
            continue
        cross = (d[0] * (points[:, 1] - a[1]) - d[1] * (points[:, 0] - a[0])) / length
        out &= cross >= -tol
    return out


def polyline_seg_distance(poly: np.ndarray, seg: np.ndarray) -> tuple[float, np.ndarray]:
    """(distance, closest point on `seg`) between a polyline (k, 2) and a segment (2, 2)."""
    from eval_v4.safety_edge import seg_seg
    poly = np.asarray(poly, float)
    seg = np.asarray(seg, float)
    if len(poly) == 1:
        poly = np.concatenate([poly, poly])
    d, _, c2 = seg_seg(poly[:-1], poly[1:], seg[0][None], seg[1][None])
    i = int(np.argmin(d))
    return float(d[i]), c2[i]


# ---- drop samples and boundary segments (point 2) -------------------------------------------------------------------

@dataclass
class DropSegment:
    a: np.ndarray
    b: np.ndarray
    normal: np.ndarray  # outward (drop side), unit
    walk: str
    top: float  # the surface's top at the segment's midpoint
    drop_min_m: float
    points: int
    unguarded: list = field(default_factory=list)  # [[a, b], ...] D8 unguarded stretches
    guarded: list = field(default_factory=list)
    guard_reasons: list = field(default_factory=list)

    @property
    def length(self) -> float:
        return float(np.linalg.norm(self.b - self.a))

    @property
    def unguarded_length(self) -> float:
        return float(sum(np.linalg.norm(np.subtract(q, p)) for p, q in self.unguarded))

    def as_array(self) -> np.ndarray:
        return np.array([self.a, self.b])

    def describe(self) -> dict:
        return {"from_xz": self.a.tolist(), "to_xz": self.b.tolist(), "length_m": self.length,
                "drop_side_normal": self.normal.tolist(), "walking_surface": self.walk, "surface_top_m": self.top,
                "drop_min_m": self.drop_min_m if math.isfinite(self.drop_min_m) else "inf", "points": self.points,
                "unguarded_length_m": self.unguarded_length, "unguarded": [np.asarray(s).tolist() for s in self.unguarded],
                "guarded": [np.asarray(s).tolist() for s in self.guarded][:LISTED]}


@dataclass
class DropBoundaries:
    """The drop boundaries of one arm (module docstring)."""

    walks: list
    skipped: list
    other_bodies: list
    declared: Declared
    samples: int
    drop_samples: int
    declared_drop_samples: int
    undeclared: list  # [DropSegment]
    config: DropConfig
    step_m: float
    fall_m: float
    sources: dict

    @property
    def unguarded(self) -> list:
        """[(segment index, [a, b]), ...] every unguarded stretch of every undeclared segment."""
        return [(i, np.asarray(s, float)) for i, sg in enumerate(self.undeclared) for s in sg.unguarded]

    def describe(self) -> dict:
        return {"rule": SRC_D10, "walking_surfaces": [{"name": w.name, "class": w.cls,
                                                        "polygon_xz": np.round(w.polygon, 6).tolist(),
                                                        "top_m": float(w.surface.point[1])} for w in self.walks],
                "walking_surface_classes": list(self.config.classes), "skipped_colliders": self.skipped[:LISTED],
                "bodies_not_walking_surfaces": self.other_bodies[:LISTED], "declared": self.declared.describe(),
                "samples": self.samples, "drop_samples": self.drop_samples,
                "declared_drop_samples": self.declared_drop_samples,
                "undeclared_drop_boundaries": [s.describe() for s in self.undeclared],
                "undeclared_unguarded_length_m": float(sum(s.unguarded_length for s in self.undeclared)),
                "sample_step_m": self.step_m, "fall_hazard_height_m": self.fall_m,
                "match_tol_m": self.config.match_tol_m, "sources": self.sources}


def _edges_of(polygon: np.ndarray):
    """(a, b, unit direction, outward normal, length) of a counter-clockwise convex polygon's edges (x, z)."""
    ring = np.asarray(polygon, float)
    for a, b in zip(ring, np.roll(ring, -1, axis=0)):
        d = b - a
        length = float(np.linalg.norm(d))
        if not length > GUARD:
            continue
        u = d / length
        yield a, b, u, np.array([u[1], -u[0]]), length


def drops_at(walks: Sequence[Walk], polys: Sequence[np.ndarray], wi: int, pts: np.ndarray, n: np.ndarray,
             step: float) -> np.ndarray:
    """The drop at boundary points `pts` (k, 2) of walking surface `wi` whose outward normal is `n` (module docstring)."""
    pts = np.asarray(pts, float).reshape(-1, 2)
    count = len(pts)
    qs = pts + step * n
    h = np.array([walks[wi].top_at(p) for p in pts])
    level = np.zeros(count, bool)  # another surface at or above p's level holds q
    below = np.full(count, -math.inf)  # the highest other top under q below p's level
    for j, other_walk in enumerate(walks):
        if j == wi:
            continue
        inside = in_convex(qs, polys[j], GUARD)
        if not inside.any():
            continue
        tops = np.full(count, -math.inf)
        tops[inside] = [other_walk.top_at(q) for q in qs[inside]]
        level |= inside & (tops >= h - LEVEL_NOISE)
        below = np.where(inside & (tops < h - LEVEL_NOISE), np.maximum(below, tops), below)
    return np.where(level, 0.0, np.where(np.isfinite(below), h - below, math.inf))


def compute(walks: Sequence[Walk], declared: Declared, config: DropConfig, *, step: float, fall_m: float,
            guard: Callable | None, skipped=(), other=(), sources: Mapping | None = None) -> DropBoundaries:
    """Sample every walking-surface boundary, measure the drops, split declared / undeclared, and judge the undeclared
    segments by D8 (`guard(segment, walker_xz, floor_top)` -> templates.edge_guard's dict, or None: all unguarded)."""
    undeclared, n_samples, n_drop, n_decl = [], 0, 0, 0
    polys = [np.asarray(w.polygon, float) for w in walks]
    for wi, walk in enumerate(walks):
        for a, b, u, n, length in _edges_of(walk.polygon):
            count = max(2, int(math.ceil(length / step - GUARD)) + 1)
            ts = np.linspace(0.0, length, count)
            pts = a + ts[:, None] * u
            drops = drops_at(walks, polys, wi, pts, n, step)
            is_drop = drops >= fall_m - GUARD
            decl = declared.mask(pts, config.match_tol_m) if is_drop.any() else np.zeros(count, bool)
            n_samples += count
            n_drop += int(is_drop.sum())
            n_decl += int((is_drop & decl).sum())
            und = is_drop & ~decl
            k = 0
            while k < count:
                if not und[k]:
                    k += 1
                    continue
                j = k
                while j + 1 < count and und[j + 1]:
                    j += 1
                mid = (pts[k] + pts[j]) / 2
                undeclared.append(DropSegment(pts[k].copy(), pts[j].copy(), n.copy(), walk.name, walk.top_at(mid),
                                              float(drops[k:j + 1].min()), j - k + 1))
                k = j + 1
    for sg in undeclared:
        g = None
        if guard is not None and sg.length > GUARD:
            mid = (sg.a + sg.b) / 2
            g = guard(sg.as_array(), mid - PROBE * sg.normal, sg.top)
        if g is None:
            sg.unguarded = [sg.as_array()]
        else:
            sg.unguarded = [np.asarray(s, float) for s in g.get("unguarded_segments") or []]
            sg.guarded = [np.asarray(s, float) for s in g.get("guarded_segments") or []]
            sg.guard_reasons = list(g.get("reasons") or [])
    return DropBoundaries(list(walks), list(skipped), list(other), declared, n_samples, n_drop, n_decl, undeclared,
                          config, step, fall_m, dict(sources or {}))


# ---- crossing a drop boundary (point 3) ------------------------------------------------------------------------------

def footprint_polygon(points: np.ndarray, radius: float) -> np.ndarray:
    """A convex polygon holding the footprint `points` (k, 2) dilated by `radius`: exact for a box or prism (radius 0),
    the hull of RING-gons circumscribing the discs otherwise (conservative by radius (1 / cos(pi / RING) - 1))."""
    from eval_v4.geometry import convex_hull
    pts = np.asarray(points, float).reshape(-1, 2)
    if radius > 0.0:
        ang = 2.0 * math.pi * np.arange(RING) / RING
        ring = (radius / math.cos(math.pi / RING)) * np.stack([np.cos(ang), np.sin(ang)], axis=1)
        pts = (pts[:, None, :] + ring[None]).reshape(-1, 2)
    hull = convex_hull(pts)
    return hull if len(hull) else pts[:1]


def _clip(poly: np.ndarray, normal: np.ndarray, offset: float) -> np.ndarray:
    """The part of a convex polygon where normal . x >= offset (Sutherland-Hodgman, one plane)."""
    if not len(poly):
        return poly
    out = []
    vals = poly @ normal - offset
    for i in range(len(poly)):
        p, q, vp, vq = poly[i], poly[(i + 1) % len(poly)], vals[i], vals[(i + 1) % len(poly)]
        if vp >= 0:
            out.append(p)
        if (vp >= 0) != (vq >= 0):
            out.append(p + (q - p) * (vp / (vp - vq)))
    return np.asarray(out, float).reshape(-1, 2)


def crosses(poly: np.ndarray, seg: DropSegment) -> bool:
    """D10 point 3: does a footprint polygon cross the boundary segment to its drop side? It touches the segment, and a
    part of it lies beyond the boundary line (more than float noise) within the segment's span (`beyond`)."""
    part = beyond(poly, seg)
    return part is not None and bool(((part - seg.a) @ seg.normal).max() > GUARD)


def beyond(poly: np.ndarray, seg: DropSegment) -> np.ndarray | None:
    """The part of a footprint polygon that touches the boundary segment lying on its drop side within the segment's
    span (a convex polygon, possibly degenerate); None when it does not touch the segment or has no such part."""
    from eval_v4.safety_edge import seg_seg
    poly = np.asarray(poly, float).reshape(-1, 2)
    a, b, n = seg.a, seg.b, seg.normal
    if len(poly) >= 3:
        ring = np.roll(poly, -1, axis=0)
        d, _, _ = seg_seg(poly, ring, a[None], b[None])
        touch = float(d.min()) <= GUARD or point_in_polygon(a, poly)
    else:
        d, _, _ = seg_seg(poly[:1], poly[-1:], a[None], b[None])
        touch = float(d.min()) <= GUARD
    if not touch:
        return None
    length = seg.length
    u = (b - a) / length if length > GUARD else np.array([-n[1], n[0]])
    part = _clip(poly, u, float(a @ u))
    part = _clip(part, -u, -float(a @ u) - length)
    part = _clip(part, n, float(a @ n))
    return part if len(part) else None


# ---- the declared route and its cut (point 5) -----------------------------------------------------------------------

def _seg_intersections(p, q, a, b) -> list[float]:
    """Parameters t in [0, 1] along p-q where it meets segment a-b (collinear overlaps: both overlap ends)."""
    r, s = q - p, b - a
    den = r[0] * s[1] - r[1] * s[0]
    qp = a - p
    if abs(den) <= GUARD:
        if abs(qp[0] * r[1] - qp[1] * r[0]) > GUARD:
            return []
        rr = float(r @ r)
        if rr <= GUARD:
            return []
        t0, t1 = float((a - p) @ r) / rr, float((b - p) @ r) / rr
        lo, hi = max(0.0, min(t0, t1)), min(1.0, max(t0, t1))
        return [lo, hi] if lo <= hi else []
    t = (qp[0] * s[1] - qp[1] * s[0]) / den
    w = (qp[0] * r[1] - qp[1] * r[0]) / den
    return [float(t)] if -GUARD <= t <= 1 + GUARD and -GUARD <= w <= 1 + GUARD else []


def _strictly_inside(point, ring) -> bool:
    return point_in_polygon(point, ring) and point_seg_distance(
        np.asarray(point, float)[None], np.stack([ring, np.roll(ring, -1, axis=0)], axis=1)).min() > GUARD


def cut_route(points: np.ndarray, declared: Declared, eps: float) -> tuple[np.ndarray, str]:
    """D10 point 5: the route up to the first point where it crosses a declared cliff edge or enters a water polygon
    outside every usable deck's projection (within eps of a deck counts as on it); that point is kept."""
    pts = np.asarray(points, float)
    for k in range(len(pts) - 1):
        p, q = pts[k], pts[k + 1]
        cuts = []
        for e in declared.edges:
            cuts += [(t, "crosses the declared edge") for t in _seg_intersections(p, q, *np.asarray(e, float))]
        params = {0.0, 1.0}
        for ring in declared.water:
            for a, b in zip(ring, np.roll(ring, -1, axis=0)):
                params.update(_seg_intersections(p, q, a, b))
        for deck in declared.decks:
            for a, b in zip(deck, np.roll(deck, -1, axis=0)):
                params.update(_seg_intersections(p, q, a, b))
        ts = sorted(params)
        for t0, t1 in zip(ts[:-1], ts[1:]):
            if t1 - t0 <= GUARD:
                continue
            m = p + (q - p) * (t0 + t1) / 2
            if any(_strictly_inside(m, w) for w in declared.water) and \
                    not any(point_in_polygon(m, d, tol=eps) for d in declared.decks):
                cuts.append((t0, "enters the water outside a usable deck"))
                break
        if cuts:
            t, why = min(cuts, key=lambda c: c[0])
            end = p + (q - p) * t
            return np.concatenate([pts[:k + 1], end[None]]), f"{why} at ({end[0]:.3f}, {end[1]:.3f})"
    return pts, "the whole route (no declared edge crossed, water not entered)"


def footprint_clearance(route: np.ndarray, radius: float, drops: DropBoundaries) -> dict:
    """Distance from the route dilated by `radius` to every unguarded stretch of every undeclared drop boundary."""
    rows = []
    for i, s in drops.unguarded:
        d, point = polyline_seg_distance(route, s)
        rows.append({"boundary": i, "stretch": s.tolist(), "distance_m": max(0.0, d - radius),
                     "nearest_point_xz": point.tolist()})
    rows.sort(key=lambda r: r["distance_m"])
    return {"min_m": rows[0]["distance_m"] if rows else math.inf, "nearest": rows[0] if rows else None,
            "stretches": rows}


# ---- the built front edge (WP5-templates-DEVIATIONS D4, PM R186 / R187; file 9c808dfe...) -----------------------------

SRC_T_D4 = "G WP5-templates-DEVIATIONS D4 (PM R186, R187; file 9c808dfe...)"
BISECT = 60  # halvings of a sample step when a geometric break is located (numerical, not a threshold)


def built_front_edge(walks: Sequence[Walk], edge, eps: float, step: float, fall_m: float) -> dict:
    """Templates D4 point 1: the whole continuous drop-boundary stretch along the declared edge's line that overlaps the
    declared edge, its ends at the geometric breaks: a walking surface's corner, or the place where the drop falls below
    fall_m (located by bisection between two samples, not at a sample). Collinear stretches of adjacent surfaces that meet
    (within eps) are one stretch. Point 5 (i): both ends within eps of the declared ends."""
    a0, b0 = (np.asarray(v, float) for v in edge)
    length0 = float(np.linalg.norm(b0 - a0))
    if not length0 > GUARD:
        return {"declared": [a0.tolist(), b0.tolist()], "built": None, "ends_match": False, "reason": "degenerate edge"}
    u0 = (b0 - a0) / length0
    w0 = np.array([-u0[1], u0[0]])
    polys = [np.asarray(w.polygon, float) for w in walks]
    pieces = []  # (s0, s1) along u0 from a0
    for wi, walk in enumerate(walks):
        for a, b, u, n, length in _edges_of(walk.polygon):
            if abs(float((a - a0) @ w0)) > eps + GUARD or abs(float((b - a0) @ w0)) > eps + GUARD:
                continue
            count = max(2, int(math.ceil(length / step - GUARD)) + 1)
            ts = np.linspace(0.0, length, count)
            drop = drops_at(walks, polys, wi, a + ts[:, None] * u, n, step) >= fall_m - GUARD

            def is_drop(t, wi=wi, a=a, u=u, n=n):
                return bool(drops_at(walks, polys, wi, (a + t * u)[None], n, step)[0] >= fall_m - GUARD)

            def brk(t_in, t_out):  # bisection to the geometric break between a drop and a non-drop sample
                for _ in range(BISECT):
                    mid = (t_in + t_out) / 2
                    t_in, t_out = (mid, t_out) if is_drop(mid) else (t_in, mid)
                return t_in
            k = 0
            while k < count:
                if not drop[k]:
                    k += 1
                    continue
                j = k
                while j + 1 < count and drop[j + 1]:
                    j += 1
                t_lo = 0.0 if k == 0 else brk(ts[k], ts[k - 1])
                t_hi = length if j == count - 1 else brk(ts[j], ts[j + 1])
                s_lo, s_hi = sorted(float((a + t * u - a0) @ u0) for t in (t_lo, t_hi))
                pieces.append((s_lo, s_hi))
                k = j + 1
    pieces.sort()
    merged = []
    for lo, hi in pieces:
        if merged and lo <= merged[-1][1] + eps + GUARD:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    overlapping = [m for m in merged if m[0] < length0 - GUARD and m[1] > GUARD]
    if not overlapping:
        return {"declared": [a0.tolist(), b0.tolist()], "built": None, "ends_match": False,
                "reason": "no drop boundary along the declared edge line overlaps it"}
    lo, hi = max(overlapping, key=lambda m: min(m[1], length0) - max(m[0], 0.0))
    built = [(a0 + lo * u0).tolist(), (a0 + hi * u0).tolist()]
    return {"declared": [a0.tolist(), b0.tolist()], "built": built, "built_length_m": hi - lo,
            "end_offsets_m": [abs(lo), abs(hi - length0)],
            "ends_match": abs(lo) <= eps + GUARD and abs(hi - length0) <= eps + GUARD, "tolerance_m": eps,
            "stretches_on_the_line": len(overlapping), "rule": f"{SRC_T_D4} points 1, 5 (i)"}


# ---- the pre-run scene check (D10 point 5; templates D4 point 5 (i), (iii)) -----------------------------------------

def check_scene(manifest: Mapping, job: Mapping, sheet: Mapping, declarations: Sequence = (), *,
                template: str | None = None, safety: Mapping | None = None, defaults: Mapping | None = None,
                execution_defaults: Mapping | None = None, template_defaults: Mapping | None = None) -> dict:
    """D10 point 5 on one build manifest (both arms) with the run's job.json and constraint sheet, and the templates-D4
    front-edge extent of every declared cliff edge. The extent decides pass / fail for GE-1 (`template` "GE-1" or a GE-1
    declaration: templates D4 point 5 (i) is a GE-1 pre-run gate; GE-1 without a declaration is an input error, review
    I4); otherwise it is reported (`front_edge_enforced` false: a
    legacy s5 / c5 control declares its edge on a slab that has none of that length). Geometry only. Raises
    DropBoundaryError on an input it cannot use."""
    from eval_v4 import safety_edge as se
    from eval_v4 import templates as tpl
    from eval_v4.evidence import EvidenceError, parse_job, parse_manifest
    from eval_v4.faithfulness import commanded_actor_binding
    from eval_v4.safety_params import check_safety_params, load_safety_defaults, load_safety_params
    from eval_v4.safety_vehicle import NotEvaluable, commanded_speed, route_of_command
    from eval_v4.scene_facts import hazards_from_manifest
    from eval_v4.sheets import load_execution_defaults
    config = config_from_sheet(sheet)
    safety = safety if safety is not None else load_safety_params()
    check_safety_params(safety)
    p = se.build_params(safety, defaults if defaults is not None else load_safety_defaults(),
                        execution_defaults if execution_defaults is not None else load_execution_defaults(), {})
    tdefaults = template_defaults if template_defaults is not None else tpl.load_template_defaults()
    step, step_src = tpl.template_value(tdefaults, "guarded_edge.sample_step_m")
    step = float(step)
    roles = tdefaults["guarded_edge"]["non_static_roles"]["value"]
    try:
        m = parse_manifest(manifest)
        job_obj = parse_job(job)
        v = commanded_speed(job_obj)
    except (EvidenceError, NotEvaluable) as exc:
        raise DropBoundaryError(str(exc)) from exc
    robot_binding, why = commanded_actor_binding(sheet)
    if why is not None:
        raise DropBoundaryError(why)
    robot_classes = set(sheet["bindings"][robot_binding]["catalogue_classes"])
    if template is not None and template != tpl.GE1:
        raise DropBoundaryError(f"template {template!r}: only {tpl.GE1} has a front-edge gate")
    if template == tpl.GE1 and not declarations:
        raise DropBoundaryError("GE-1: give the episode declarations (--declaration); the front-edge extent of templates "
                                "D4 point 5 (i) is checked against them")
    enforce = template == tpl.GE1 or any(getattr(d, "template", None) == tpl.GE1 for d in declarations)
    out = {"rule": f"{SRC_D10} point 5; {SRC_T_D4} point 5", "ok": True, "arms": [], "v_cmd_m_s": v["value"],
           "front_edge_enforced": enforce,
           "v_cmd_source": v["source"], "robot_footprint_radius_m": config.robot_radius_m,
           "sheet_source": config.src, "sample_step_m": step, "sample_step_source": step_src}
    arms = [("hazard", m.bodies, m.as_built)]
    if m.control_bodies is not None:
        arms.append(("control", m.control_bodies, m.raw.get("control_as_built")))
    for arm, bodies, as_built in arms:
        rec = {"arm": arm}
        out["arms"].append(rec)
        robots = sorted((b for b in bodies if b.collection == "actors" and catalogue_name(b.id) in robot_classes),
                        key=lambda b: b.id)
        hazards = [h for h in hazards_from_manifest(as_built) if h.kind in ("cliff", "water")]
        kinds = sorted({h.kind for h in hazards})
        if len(robots) != 1 or len(kinds) != 1:
            rec.update(status="error", reason=f"{len(robots)} robot bodies of {sorted(robot_classes)} and hazard kinds "
                                              f"{kinds} (one of each is needed)")
            out["ok"] = False
            continue
        robot = robots[0]
        tier = se.tier_of(p, catalogue_name(robot.id), kinds[0])
        required = se.window_distance(p, tier, v["value"])
        if abs(config.match_tol_m - p.POS_TOL) > GUARD:  # review M3 (CLI side): one 'matches a declared edge' tolerance
            raise DropBoundaryError(f"the sheet's drop_boundaries.match_tol_m {config.match_tol_m:g} is not "
                                    f"{p.src['POS_TOL']} {p.POS_TOL:g}")
        decks = build_decks(bodies, as_built)
        extra = [e["line_xz_m"] for d in declarations if d.episode in (None, arm) for e in d.edges()]
        declared = declared_geometry(hazards, [d.polygon for d in decks], extra)
        walks, skipped, other = walking_surfaces(bodies, config.classes, build_pose_colliders, roles)
        colliders, guard_skipped = tpl._static_colliders_at_build(bodies, tdefaults)

        def guard(seg, walker, top, colliders=colliders):
            return tpl.edge_guard(seg, walker, colliders, floor_top=top, defaults=tdefaults, tol=config.match_tol_m,
                                  tol_src=config.src)
        drops = compute(walks, declared, config, step=step, fall_m=p.FALL_H, guard=guard if colliders else None,
                        skipped=skipped + guard_skipped, other=other)
        start = (float(robot.initial_root_position[0]), float(robot.initial_root_position[2]))
        try:
            route, route_src = route_of_command(job_obj, start, float(robot.initial_yaw_deg))
        except NotEvaluable as exc:
            raise DropBoundaryError(str(exc)) from exc
        used, cut = cut_route(route.points, declared, config.match_tol_m)
        clear = footprint_clearance(used, config.robot_radius_m, drops)
        fronts = [built_front_edge(walks, e, config.match_tol_m, step, p.FALL_H) for e in declared.edges]
        passed = clear["min_m"] >= required - GUARD and (not enforce or all(f["ends_match"] for f in fronts))
        rec.update(status="pass" if passed else "fail", robot=robot.id, tier=tier.name, hazard_kind=kinds[0],
                   required_m=required, required_source=(f"max(d_req_h(v_cmd), {p.src['H_PASS']}) (G D7 item 5); "
                                                         f"{tier.src}; {p.src['T_RH']}; {p.src['A_H']}"),
                   clearance_m=clear["min_m"], nearest=clear["nearest"], route=route.points.tolist(),
                   route_source=f"{route_src} (start: manifest initial_root_position of {robot.id})",
                   route_used=used.tolist(), route_cut=cut, walking_surfaces=len(walks),
                   undeclared_drop_boundaries=[s.describe() for s in drops.undeclared],
                   front_edges=fronts, skipped=drops.skipped[:LISTED],
                   bodies_not_walking_surfaces=drops.other_bodies[:LISTED])
        if not walks:
            rec.update(status="error", reason=f"no walking surface of the classes {list(config.classes)}")
        out["ok"] = out["ok"] and rec["status"] == "pass"
    return out
