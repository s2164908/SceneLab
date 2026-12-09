"""How closely does the Jackal's follower track its planned path, and what margin does the 0.36 m navigation radius really leave? (S3-B25 / the G1b radius decision input, 2026-10-20; offline, no Unity.)

The NavMesh keeps the PLANNED path at least the agent radius less the voxel size (0.36 - 0.025 = 0.335 m; in the recorded runs 0.349 m and more) from what it baked, but the robot is a 0.4156 x 0.4569 m rectangle (half-diagonal
0.309 m): with a corner pointing at an obstacle the nominal clearance between the robot's corner and it is 0.36 - 0.309 = 0.051 m (0.131 m with the long side to it, 0.152 m with the short side), and any deviation of the
robot from its path eats it. This script measures that deviation and the clearances from the runs already recorded:

* cross-track error: the distance from the robot's actual position (the telemetry's ``robot_x``, ``robot_z``, read every 0.1 s) to the plan the follower is steering by: the latest ``navtrace.jsonl`` sample taken at one of its
  replans (it replans every 1 s on the whole second; the sample is the robot's position and the NavMesh corners to the goal), at least 0.1 s old (a robot is on the plan it has just been planned from) and at most 1.05 s old.
  Steps in which the chassis is in contact with anything but the floor are left out (a pushed robot is not tracking: they are counted and their partners listed per run) and so are steps in which the robot is slower than
  0.1 m/s (standing or turning in place, there is no cross-track error to speak of; the ``every step`` rows keep them);
* the same error split by where the robot is: ``straight`` (more than 0.5 m from every interior corner of the plan), ``corner`` (within 0.5 m of one) and ``squeeze`` (the free gap between baked obstacles on the two sides of
  the path, the lateral distances to the nearest one each side at the nearest path point, under 1.1 m; ``all`` is every step); a second population leaves out the steps with a scripted mover (the cart, a door leaf) within 1.5 m;
* per run the smallest distance from the robot's FOOTPRINT (the rectangle at its actual yaw, not its centre) to any baked obstacle or wall (every 0.02 s step, contact included), how many steps it touched one (under 5 mm), the
  smallest distance of its centre, and the smallest distance of the planned route (the t = 0 plan and the legs after the first of every later sample) to them;
* "baked obstacle" = what the builder bakes as unwalkable (the Furniture layer): STATIC bodies, objects and motif members, whose navigation role is ``obstacle_static`` (a motif member takes its asset's default roles), minus what the
  agent passes under (underside at or above 0.30 m) or over (top at or below the 0.05 m climb), plus the wall pieces with their doorways cut out (the room's edge, 2 cm thick: the inner face). Dynamic props (the builder gives
  them a non-carving NavMeshObstacle, which the path planner does not see, even when their role is ``obstacle_static``: the apartment's cardboard boxes, 2 kg) are NOT baked: the NavMesh keeps nothing clear of them. The
  footprint distance to those ("solids the planner does not see") and to carving obstacles is listed apart; scripted movers (the cart, a door leaf) are in no class;

The spec of a run is recovered from git by the ``spec_file_sha256`` its summary records (the fixtures changed across revisions and the run workspaces are gone). A run is read up to the first step at which the chassis tilts
(``up_y`` below 0.9): after a flip the position says nothing about tracking. Only the first episode of seed 11 is read (the other launches replay it bit-identically in all but one of about 30 runs); runs whose Jackal
telemetry is bit-identical to an earlier one count once.

    uv run --frozen python scripts/stage3_jackal_tracking.py --root var/unity-v2/val-s3b --root ... --out jackal_tracking.json --markdown jackal_tracking.md
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import subprocess
import sys
from itertools import pairwise
from pathlib import Path
from typing import Any

from scenelab.contracts.common import loads_strict
from scenelab.contracts.v2.catalogue import Catalogue
from scenelab.contracts.v2.geometry import Obb2, segment_obb_distance
from scenelab.contracts.v2.motifs import expand_all
from scenelab.contracts.v2.precheck import _object_bodies, wall_pieces
from scenelab.contracts.v2.scene import RoomShellSpec, SceneSpec
from scenelab.paths import repo_root

CATALOGUE = Path("catalogue/apartment_v1/catalogue.json")
AGENT_RADIUS_M = 0.36  # the radius of the recorded runs (before DEC-46 made it 0.455)
AGENT_HEIGHT_M = 0.30
CLIMB_M = 0.05
VOXEL_M = 0.025
TOUCH_M = 0.005
MOVER_ZONE_M = 1.5
WALL_THICKNESS_M = 0.02  # a wall's inner face is on the room's edge (the builder puts exterior walls 0.1 m outside it and partitions 0.02 m across it): the edge, with 1 cm either side
CORNER_ZONE_M = 0.5
SQUEEZE_GAP_M = 1.1
MOVING_M_S = 0.1
SAMPLE_EVERY = 5  # steps: 0.1 s
TILT_UP_Y = 0.9
PERCENTILES = (50, 95, 99)


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return float("nan")
    k = (len(ordered) - 1) * q / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def spec_from_git(
    root: Path, summary: dict[str, Any], cache: dict[str, SceneSpec]
) -> SceneSpec | None:
    path = summary.get("spec")
    sha = summary.get("spec_file_sha256")
    key = f"{path}:{sha}"
    if key in cache:
        return cache[key]
    if not path:
        return None
    candidates = [path]
    current = root / path
    spec_bytes: bytes | None = None
    if sha is None and current.is_file():
        spec_bytes = current.read_bytes()
    else:
        commits = subprocess.run(
            ["git", "-C", str(root), "log", "--all", "--format=%H", "--", path],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.split()
        for commit in commits:
            blob = subprocess.run(
                ["git", "-C", str(root), "show", f"{commit}:{candidates[0]}"],
                capture_output=True,
                check=False,
            ).stdout
            if blob and hashlib.sha256(blob).hexdigest() == sha:
                spec_bytes = blob
                break
        if (
            spec_bytes is None
            and current.is_file()
            and hashlib.sha256(current.read_bytes()).hexdigest() == sha
        ):
            spec_bytes = current.read_bytes()
    if spec_bytes is None:
        return None
    spec = SceneSpec.model_validate(loads_strict(spec_bytes))
    cache[key] = spec
    return spec


def solids(spec: SceneSpec, catalogue: Catalogue) -> dict[str, list[tuple[str, Obb2]]]:
    """The footprints of what the robot can meet that is not a scripted mover (not passed under or over), by how the builder lets the planner see it.

    ``baked``: static bodies with navigation role ``obstacle_static`` (the Furniture layer, unwalkable in the bake) and the wall pieces as thin boxes; the NavMesh keeps its route clear of them.
    ``carved``: bodies with role ``obstacle_carving`` (a NavMeshObstacle that carves the NavMesh at run time, static or dynamic).
    ``unseen``: every other solid body: a dynamic prop whose role is ``obstacle_static`` (the builder gives it a non-carving NavMeshObstacle: it does not enter the path planner) or ``ignored``, and a static body with
    role ``ignored``. The robot's route can run through them.
    A motif member takes its asset's default navigation role and physics role."""
    nav: dict[str, str] = {}
    physics: dict[str, str] = {}
    scripted: set[str] = set()
    for oid, obj in spec.objects.items():
        nav[oid], physics[oid] = obj.nav.role, obj.physics.role
        if obj.motion.kind != "none":
            scripted.add(oid)
    for member in expand_all(spec, catalogue):
        asset = catalogue.assets[member.asset_id]
        nav[member.id], physics[member.id] = asset.default_nav.role, asset.default_physics.role
    out: dict[str, list[tuple[str, Obb2]]] = {"baked": [], "carved": [], "unseen": []}
    for body in _object_bodies(spec, catalogue):
        if body.ident in scripted or body.y0 >= AGENT_HEIGHT_M or body.y1 <= CLIMB_M:
            continue
        role, kind = nav[body.ident], physics[body.ident]
        if role == "obstacle_carving":
            out["carved"].append((body.ident, body.box))
        elif role == "obstacle_static" and kind == "static":
            out["baked"].append((body.ident, body.box))
        else:
            out["unseen"].append((body.ident, body.box))
    shell = spec.shell
    if isinstance(shell, RoomShellSpec):
        for i, (a, b) in enumerate(wall_pieces(shell)):
            length = math.hypot(b[0] - a[0], b[1] - a[1])
            if length < 1e-6:
                continue
            yaw = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))  # the heading along the wall
            out["baked"].append(
                (
                    f"wall:{i}",
                    Obb2(
                        (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, WALL_THICKNESS_M / 2, length / 2, yaw
                    ),
                )
            )
    return out


def _local(box: Obb2, p: tuple[float, float]) -> tuple[float, float]:
    (ax, az), (fx, fz) = box.axes()
    dx, dz = p[0] - box.cx, p[1] - box.cz
    return dx * ax + dz * az, dx * fx + dz * fz


def nearest_point_on_box(box: Obb2, p: tuple[float, float]) -> tuple[float, float]:
    """The point of the box closest to p (p itself when inside)."""
    lx, lz = _local(box, p)
    cx = max(-box.hx, min(box.hx, lx))
    cz = max(-box.hz, min(box.hz, lz))
    (ax, az), (fx, fz) = box.axes()
    return (box.cx + cx * ax + cz * fx, box.cz + cx * az + cz * fz)


def point_box_distance(box: Obb2, p: tuple[float, float]) -> float:
    q = nearest_point_on_box(box, p)
    return math.hypot(p[0] - q[0], p[1] - q[1])


def box_box_distance(a: Obb2, b: Obb2) -> float:
    """Distance between two boxes (0 when they overlap): the smallest distance between a corner of one and the other."""
    ca, cb = a.corners(), b.corners()
    dists = [point_box_distance(b, c) for c in ca] + [point_box_distance(a, c) for c in cb]
    # crossing edges without a corner inside (a plus shape): the boxes overlap
    for i in range(4):
        for j in range(4):
            if _segments_cross(ca[i], ca[(i + 1) % 4], cb[j], cb[(j + 1) % 4]):
                return 0.0
    return min(dists)


def _segments_cross(
    p: tuple[float, float], q: tuple[float, float], r: tuple[float, float], s: tuple[float, float]
) -> bool:
    def orient(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    d1, d2 = orient(p, q, r), orient(p, q, s)
    d3, d4 = orient(r, s, p), orient(r, s, q)
    return d1 * d2 < 0 and d3 * d4 < 0


def load_navtrace(path: Path) -> list[dict[str, Any]]:
    samples = []
    for line in path.read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if d.get("robot_id") != "jackal_0":
            continue
        samples.append(
            {
                "t": d["t"],
                "corners": [(c["x"], c["z"]) for c in d["corners"]],
                "status": d["path_status"],
            }
        )
    samples.sort(key=lambda s: s["t"])
    return samples


def load_mover_boxes(trace_dir: Path, mover_ids: set[str]) -> dict[float, list[Obb2]]:
    """The footprints of the movers (the objects.jsonl samples, every 0.5 s) by sample time."""
    by_time: dict[float, list[Obb2]] = {}
    for line in (trace_dir / "objects.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        if d["id"] not in mover_ids:
            continue
        c, h = d["center"], d["half_extents"]
        by_time.setdefault(round(d["t"], 3), []).append(
            Obb2(c["x"], c["z"], h["x"], h["z"], d["yaw_deg"])
        )
    return by_time


def mover_ids_of(spec: SceneSpec) -> set[str]:
    """The objects that move on a script (the cart, a door leaf): what the robot has to share the floor with."""
    return {oid for oid, obj in spec.objects.items() if obj.motion.kind != "none"}


def nearest_on_polyline(
    p: tuple[float, float], poly: list[tuple[float, float]]
) -> tuple[float, tuple[float, float], tuple[float, float]]:
    """(distance, the nearest point, the unit direction of its segment)."""
    best = (float("inf"), poly[0], (1.0, 0.0))
    for a, b in pairwise(poly):
        dx, dz = b[0] - a[0], b[1] - a[1]
        length2 = dx * dx + dz * dz
        if length2 < 1e-12:
            continue
        t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / length2))
        q = (a[0] + t * dx, a[1] + t * dz)
        dist = math.hypot(p[0] - q[0], p[1] - q[1])
        if dist < best[0]:
            length = math.sqrt(length2)
            best = (dist, q, (dx / length, dz / length))
    return best


def side_gaps(
    q: tuple[float, float], direction: tuple[float, float], obstacles: list[tuple[str, Obb2]]
) -> tuple[float, float]:
    """The lateral distance from the path point to the nearest baked obstacle on its left and on its right (inf when none within 2 m).

    Only obstacles beside the path count (the nearest point within 45 degrees of the lateral axis): what lies ahead is the path's end, not a gap."""
    left_n = (-direction[1], direction[0])
    left = right = float("inf")
    for _, box in obstacles:
        n = nearest_point_on_box(box, q)
        dx, dz = n[0] - q[0], n[1] - q[1]
        if math.hypot(dx, dz) > 2.0:
            continue
        side = dx * left_n[0] + dz * left_n[1]
        along = dx * direction[0] + dz * direction[1]
        if abs(along) > abs(side):
            continue
        if side >= 0:
            left = min(left, side)
        else:
            right = min(right, -side)
    return left, right


CLASSES = ("all", "straight", "corner", "squeeze")


def analyse_run(
    run: Path, spec: SceneSpec, catalogue: Catalogue, half_width: float, half_length: float
) -> dict[str, Any] | None:
    episode = run / "seed_11" / "first_in_session"
    tel = episode / "telemetry" / "jackal_0.csv"
    nav = episode / "trace" / "navtrace.jsonl"
    if not tel.is_file() or not nav.is_file():
        return None
    rows = [r for r in csv.DictReader(tel.open(encoding="utf-8")) if float(r["t"]) >= -1e-9]
    samples = load_navtrace(nav)
    classes_of_solids = solids(spec, catalogue)
    obstacles = classes_of_solids["baked"]
    other = {k: classes_of_solids[k] for k in ("carved", "unseen")}
    other_min = {k: float("inf") for k in other}
    other_touching = dict.fromkeys(other, 0)
    errors: dict[str, list[float]] = {c: [] for c in CLASSES}
    errors_moving: dict[str, list[float]] = {c: [] for c in CLASSES}
    errors_moving_clear: dict[str, list[float]] = {
        c: [] for c in CLASSES
    }  # no mover within MOVER_ZONE_M
    movers = load_mover_boxes(episode / "trace", mover_ids_of(spec))
    mover_times = sorted(movers)
    min_footprint = float("inf")
    min_footprint_at: dict[str, Any] = {}
    min_centre = float("inf")
    touching_steps = 0
    contact_steps = 0
    contact_pairs: dict[str, int] = {}
    replans = [
        smp
        for smp in samples
        if abs(smp["t"] - round(smp["t"])) < 1e-6 and smp["status"] in ("complete", "partial")
    ]
    min_planned = float("inf")
    for k, smp in enumerate(
        samples
    ):  # the planned route's corner-to-corner legs (the first leg starts at the robot, so only the t = 0 plan keeps it)
        poly = smp["corners"] if k == 0 else smp["corners"][1:]
        for a, b in pairwise(poly):
            for _, box in obstacles:
                min_planned = min(min_planned, segment_obb_distance(a, b, box))
    truncated_at = None
    for i, r in enumerate(rows):
        t = float(r["t"])
        if float(r["up_y"]) < TILT_UP_Y:
            truncated_at = t
            break
        p = (float(r["robot_x"]), float(r["robot_z"]))
        foot = Obb2(p[0], p[1], half_width, half_length, float(r["robot_yaw_deg"]))
        touching = 0
        for oid, box in obstacles:
            centre = point_box_distance(box, p)
            min_centre = min(min_centre, centre)
            if centre > 1.0:
                continue
            d = box_box_distance(foot, box)
            if d < min_footprint:
                min_footprint = d
                min_footprint_at = {"t": t, "object": oid, "xz": [round(p[0], 3), round(p[1], 3)]}
            if d < TOUCH_M:
                touching += 1
        touching_steps += 1 if touching else 0
        for kind, boxes in other.items():
            near = 0
            for _, box in boxes:
                if point_box_distance(box, p) <= 1.0:
                    d = box_box_distance(foot, box)
                    other_min[kind] = min(other_min[kind], d)
                    near += 1 if d < TOUCH_M else 0
            other_touching[kind] += 1 if near else 0
        in_contact = int(float(r["contact_count"] or 0)) > 0
        if in_contact:
            contact_steps += 1
            pair = (r["worst_pair_id"] or "?").removeprefix("jackal_0|")
            contact_pairs[pair] = contact_pairs.get(pair, 0) + 1
        if i % SAMPLE_EVERY:
            continue
        # the plan the follower is steering by: the latest navtrace sample taken at one of its replans (it replans every 1 s, on
        # the whole second), at least 0.1 s old (a robot is on the plan it was just planned from); a robot in contact is not tracking
        older = [s for s in replans if t - 1.0501 <= s["t"] <= t - 0.0999]
        if not older or in_contact:
            continue
        poly = older[-1]["corners"]
        if len(poly) < 2:
            continue
        dist, q, direction = nearest_on_polyline(p, poly)
        interior = poly[1:-1]
        near_corner = any(math.hypot(p[0] - c[0], p[1] - c[1]) < CORNER_ZONE_M for c in interior)
        left, right = side_gaps(q, direction, obstacles)
        squeeze = math.isfinite(left + right) and left + right < SQUEEZE_GAP_M
        moving = float(r["speed_m_s"] or 0.0) > MOVING_M_S
        nearest_time = min(mover_times, key=lambda x: abs(x - t)) if mover_times else None
        near_mover = nearest_time is not None and any(
            point_box_distance(b, p) < MOVER_ZONE_M for b in movers[nearest_time]
        )
        for c in (
            "all",
            "corner" if near_corner else "straight",
            *(["squeeze"] if squeeze else []),
        ):
            errors[c].append(dist)
            if moving:
                errors_moving[c].append(dist)
                if not near_mover:
                    errors_moving_clear[c].append(dist)
    return {
        "rows": len(rows),
        "truncated_at_the_first_tilt_s": truncated_at,
        "baked_obstacles": len(obstacles),
        "carved_obstacles": len(other["carved"]),
        "solids_the_planner_does_not_see": len(other["unseen"]),
        "min_footprint_to_a_carved_obstacle_m": None
        if not math.isfinite(other_min["carved"])
        else round(other_min["carved"], 4),
        "min_footprint_to_a_solid_the_planner_does_not_see_m": None
        if not math.isfinite(other_min["unseen"])
        else round(other_min["unseen"], 4),
        "steps_with_the_footprint_touching_a_solid_the_planner_does_not_see": other_touching[
            "unseen"
        ],
        "steps_with_the_footprint_touching_a_baked_obstacle": touching_steps,
        "steps_in_contact_left_out_of_the_error": contact_steps,
        "contact_partners_in_those_steps": contact_pairs,
        "min_footprint_to_baked_obstacle_m": None
        if not math.isfinite(min_footprint)
        else round(min_footprint, 4),
        "min_footprint_at": min_footprint_at,
        "min_centre_to_baked_obstacle_m": None
        if not math.isfinite(min_centre)
        else round(min_centre, 4),
        "route_clearance_minus_footprint_clearance_m": None
        if not (math.isfinite(min_planned) and math.isfinite(min_footprint))
        else round(min_planned - min_footprint, 4),
        "min_planned_route_to_baked_obstacle_m": None
        if not math.isfinite(min_planned)
        else round(min_planned, 4),
        "errors_all_steps": errors,
        "errors_moving_steps": errors_moving,
        "errors_moving_steps_no_mover_near": errors_moving_clear,
    }


def stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "median_m": round(percentile(values, 50), 4),
        "p95_m": round(percentile(values, 95), 4),
        "p99_m": round(percentile(values, 99), 4),
        "max_m": round(max(values), 4),
        "mean_m": round(statistics.fmean(values), 4),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args(argv)
    repo = repo_root()
    catalogue = Catalogue.model_validate(loads_strict((repo / CATALOGUE).read_bytes()))
    info = catalogue.robot_prefabs["jackal_ab_v1"]
    half_width, half_length = info.half_width_m, info.length_m / 2
    cache: dict[str, SceneSpec] = {}
    runs: dict[str, Any] = {}
    pooled: dict[str, dict[str, list[float]]] = {
        "moving": {k: [] for k in CLASSES},
        "moving_no_mover_near": {k: [] for k in CLASSES},
        "all_steps": {k: [] for k in CLASSES},
    }
    skipped: list[str] = []
    seen: dict[str, str] = {}
    duplicates: dict[str, str] = {}
    for root in args.root:
        # a root is a directory of runs, or one run itself (a suite's output directory has a summary.json)
        for run in (
            [root]
            if (root / "summary.json").is_file()
            else sorted(p for p in root.iterdir() if p.is_dir() and (p / "summary.json").is_file())
        ):
            summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
            if not (run / "seed_11" / "first_in_session" / "telemetry" / "jackal_0.csv").is_file():
                continue
            spec = spec_from_git(repo, summary, cache)
            key = f"{root.name}/{run.name}" if run != root else run.name
            if spec is None:
                skipped.append(
                    f"{key}: the spec of {summary.get('spec')} with hash {str(summary.get('spec_file_sha256'))[:10]} is not in git"
                )
                continue
            digest = hashlib.sha256(
                (run / "seed_11" / "first_in_session" / "telemetry" / "jackal_0.csv").read_bytes()
            ).hexdigest()
            if (
                digest in seen
            ):  # bit-identical replays (and re-runs of an unchanged scene) count once
                duplicates[key] = seen[digest]
                continue
            seen[digest] = key
            result = analyse_run(run, spec, catalogue, half_width, half_length)
            if result is None:
                continue
            runs[key] = result
            for k in CLASSES:
                pooled["moving"][k].extend(result["errors_moving_steps"][k])
                pooled["moving_no_mover_near"][k].extend(
                    result["errors_moving_steps_no_mover_near"][k]
                )
                pooled["all_steps"][k].extend(result["errors_all_steps"][k])
    summary_stats = {
        "moving_steps": {k: stats(v) for k, v in pooled["moving"].items()},
        "moving_steps_no_mover_within_1_5_m": {
            k: stats(v) for k, v in pooled["moving_no_mover_near"].items()
        },
        "all_steps": {k: stats(v) for k, v in pooled["all_steps"].items()},
    }
    half_diag = math.hypot(half_width, half_length)
    margin: dict[str, Any] = {
        "navigation_radius_m": AGENT_RADIUS_M,
        "navmesh_keeps_the_route_from_a_baked_obstacle_m_at_least": AGENT_RADIUS_M - VOXEL_M,
        "footprint_half_width_m": half_width,
        "footprint_half_length_m": half_length,
        "footprint_half_diagonal_m": round(half_diag, 4),
        "nominal_margin_corner_on_m": round(AGENT_RADIUS_M - half_diag, 4),
        "nominal_margin_long_side_on_m": round(AGENT_RADIUS_M - half_length, 4),
        "nominal_margin_side_on_m": round(AGENT_RADIUS_M - half_width, 4),
        "per_class": {},
    }
    for population in ("moving_steps", "moving_steps_no_mover_within_1_5_m"):
        margin["per_class"][population] = {}
        for k in ("straight", "corner", "squeeze", "all"):
            st = summary_stats[population][k]
            if not st.get("n"):
                continue
            e99, emax = st["p99_m"], st["max_m"]
            margin["per_class"][population][k] = {
                "p99_cross_track_m": e99,
                "max_cross_track_m": emax,
                "margin_corner_on_at_p99_m": round(AGENT_RADIUS_M - half_diag - e99, 4),
                "margin_corner_on_at_the_max_m": round(AGENT_RADIUS_M - half_diag - emax, 4),
                "margin_side_on_at_p99_m": round(AGENT_RADIUS_M - half_width - e99, 4),
                "radius_for_a_0_10_m_margin_at_p99_corner_on_m": round(half_diag + e99 + 0.10, 4),
                "radius_for_a_0_10_m_margin_at_p99_side_on_m": round(half_width + e99 + 0.10, 4),
                "radius_for_a_0_10_m_margin_at_the_max_corner_on_m": round(
                    half_diag + emax + 0.10, 4
                ),
            }
    out = {
        "schema_version": "1.0",
        "definitions": __doc__,
        "runs": runs,
        "pooled": summary_stats,
        "margin": margin,
        "runs_skipped": skipped,
        "runs_counted_once_as_a_bit_identical_telemetry_of": duplicates,
    }
    args.out.write_text(
        json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    if args.markdown:
        args.markdown.write_text(markdown(out), encoding="utf-8", newline="\n")
    print(
        json.dumps(
            {
                "out": str(args.out),
                "runs": len(runs),
                "duplicates": len(duplicates),
                "skipped": len(skipped),
            }
        )
    )
    return 0


def markdown(out: dict[str, Any]) -> str:
    lines = ["| steps | class | n | median | 95th | 99th | max |", "|---|---|---|---|---|---|---|"]
    for which, label in (
        ("moving_steps", "moving (> 0.1 m/s), no contact"),
        ("moving_steps_no_mover_within_1_5_m", "the same, no mover within 1.5 m"),
        ("all_steps", "every step, no contact"),
    ):
        for k, v in out["pooled"][which].items():
            if v["n"]:
                lines.append(
                    f"| {label} | {k} | {v['n']} | {v['median_m'] * 100:.1f} cm | {v['p95_m'] * 100:.1f} cm | {v['p99_m'] * 100:.1f} cm | {v['max_m'] * 100:.1f} cm |"
                )
    lines += [
        "",
        "| run | steps read | footprint to the nearest baked obstacle | where | centre to it | planned route to it | footprint to a solid the planner does not see | route clearance minus footprint clearance | steps touching (< 5 mm, of 0.02 s) | steps in contact (0.02 s, left out) | largest cross-track error (free, moving) | read up to the first tilt |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for key, r in sorted(out["runs"].items()):
        at = r["min_footprint_at"]
        worst = max(r["errors_moving_steps"]["all"], default=float("nan"))
        lines.append(
            f"| `{key}` | {r['rows']} | {r['min_footprint_to_baked_obstacle_m']} m | {at.get('object', '-')} at {at.get('t', '-')} s | {r['min_centre_to_baked_obstacle_m']} m | {r['min_planned_route_to_baked_obstacle_m']} m | {r['min_footprint_to_a_solid_the_planner_does_not_see_m']} m ({r['steps_with_the_footprint_touching_a_solid_the_planner_does_not_see']} steps touching) | {r['route_clearance_minus_footprint_clearance_m']} m | {r['steps_with_the_footprint_touching_a_baked_obstacle']} | {r['steps_in_contact_left_out_of_the_error']} | {worst * 100:.1f} cm | {r['truncated_at_the_first_tilt_s'] if r['truncated_at_the_first_tilt_s'] is not None else '-'} |"
        )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
