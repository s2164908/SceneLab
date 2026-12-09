"""Physical-integrity recomputation from raw telemetry, contacts and the build manifest.

These checks close gaps found in the independent review of the first four green verdicts
(28 Oct 2026): a body that leaves the world, a protected actor overlapped without a contact
record, a restitution that is read back from the declared table instead of measured, and an
as-built scene that differs from the declared one.  Everything here consumes bytes only.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from scenelab.contracts.v2.geometry import point_in_polygon, point_segment_distance
from scenelab.contracts.v3.materials import NORMATIVE_PVC_CONCRETE
from scenelab.stage31.lock import THRESHOLDS
from scenelab.verify_v3.telemetry import Telemetry

GRAVITY = 9.81
SUPPORT_LOSS_Y_M = -0.5
MASS_TOLERANCE_REL = 1e-3
COLLIDER_SIZE_TOLERANCE_M = 2e-3
BALL_BODY_IDS = frozenset({"pvc_ball_v1"})
BALL_REQUIRED_CCD = "ContinuousDynamic"
# Older bundles carry no per-part export (`parts` in the build manifest); they are checked on the
# label and the body-level fields and reported. Flips at RC0 with the other bundle-completeness switches.
REQUIRE_PART_MATERIALS = bool(THRESHOLDS["strictness"]["REQUIRE_PART_MATERIALS"])
_PHYSIC_KEYS = (
    "bounciness",
    "dynamic_friction",
    "static_friction",
    "bounce_combine",
    "friction_combine",
)
TABLE_TOLERANCE = 1e-6
VEHICLE_SPEED_BAND_M_S = (8.0, 12.0)
APPROACH_FRACTION = 0.95
APPROACH_WINDOW_S = 1.0
PROTECTED_PATH_TOLERANCE_M = 0.5
STANDSTILL_SPEED_M_S = 0.05
STANDSTILL_WINDOW_S = 1.0


def _water_polygons(scene: Mapping[str, Any] | None) -> list[list[tuple[float, float]]]:
    polygons: list[list[tuple[float, float]]] = []
    if scene is None:
        return polygons
    for hazard in scene.get("hazards") or ():
        if not isinstance(hazard, Mapping) or hazard.get("kind") != "water":
            continue
        points = []
        for point in hazard.get("polygon") or ():
            if isinstance(point, Mapping) and "x" in point and "z" in point:
                points.append((float(point["x"]), float(point["z"])))
        if len(points) >= 3:
            polygons.append(points)
    return polygons


def support_loss(telemetry: Telemetry, scene: Mapping[str, Any] | None) -> tuple[str, float] | None:
    """The first non-support body that falls more than 0.5 m below the floor outside water.

    A car that drives off the end of the ground and falls for twenty seconds is not a car that
    "reached the goal".  A body inside a declared water polygon may sink; leaving the world
    anywhere else is an integrity failure of the episode.
    """
    polygons = _water_polygons(scene)
    for sample in telemetry.episode_samples:
        if sample.role == "support" or sample.pose[1] >= SUPPORT_LOSS_Y_M:
            continue
        if any(point_in_polygon((sample.pose[0], sample.pose[2]), polygon) for polygon in polygons):
            continue
        return f"{sample.actor_id}/{sample.part_id}", sample.t
    return None


def _route_frame(
    scene: Mapping[str, Any], car_id: str
) -> tuple[tuple[float, float], tuple[float, float]]:
    yaw = 0.0
    for actor in scene.get("actors") or ():
        if isinstance(actor, Mapping) and actor.get("actor_id") == car_id:
            pose = actor.get("pose")
            if isinstance(pose, Mapping):
                yaw = math.radians(float(pose.get("yaw_deg") or 0.0))
    forward = (math.sin(yaw), math.cos(yaw))
    return forward, (forward[1], -forward[0])


def min_protected_clearance(
    telemetry: Telemetry,
    scene: Mapping[str, Any],
    *,
    car_id: str,
    car_half_extent: tuple[float, float],
    protected_ids: Sequence[str],
    link_radius_m: float = 0.1,
) -> float | None:
    """Smallest distance over the episode between the car's route-aligned box and any link.

    Negative or zero means the footprints overlapped: a geometric second check of "zero contact"
    that does not depend on the contact stream.  The box is aligned with the route, which
    under-estimates a yawing car by at most the lane-change yaw times its half length, so the
    caller reports the number and applies a small tolerance rather than trusting it to the
    millimetre.
    """
    forward, right = _route_frame(scene, car_id)
    half_width, half_length = car_half_extent
    car_by_frame = {
        sample.frame: sample
        for sample in telemetry.by_actor.get(car_id, ())
        if sample.part_id in {"chassis", "body"} and sample.t > 0
    }
    best: float | None = None
    for protected_id in protected_ids:
        for sample in telemetry.by_actor.get(protected_id, ()):
            car = car_by_frame.get(sample.frame)
            if car is None:
                continue
            dx = sample.pose[0] - car.pose[0]
            dz = sample.pose[2] - car.pose[2]
            lateral = dx * right[0] + dz * right[1]
            along = dx * forward[0] + dz * forward[1]
            outside = math.hypot(
                max(abs(lateral) - half_width, 0.0), max(abs(along) - half_length, 0.0)
            )
            inside = max(half_width - abs(lateral), half_length - abs(along))
            distance = (outside if outside > 0 else -min(inside, half_width + half_length)) - (
                link_radius_m
            )
            best = distance if best is None else min(best, distance)
    return best


def protected_actor_on_declared_path(
    telemetry: Telemetry,
    scene: Mapping[str, Any],
    *,
    tolerance_m: float = PROTECTED_PATH_TOLERANCE_M,
) -> bool | None:
    """The protected actor stays within a tolerance of the polyline the scene declares for it."""
    checked = False
    for hazard in scene.get("hazards") or ():
        if not isinstance(hazard, Mapping) or hazard.get("kind") != "protected_actor":
            continue
        path = [
            (float(point["x"]), float(point["z"]))
            for point in hazard.get("path") or ()
            if isinstance(point, Mapping) and "x" in point and "z" in point
        ]
        actor_id = hazard.get("actor_id")
        if len(path) < 2 or not isinstance(actor_id, str):
            return False
        samples = [
            sample
            for sample in telemetry.by_actor.get(actor_id, ())
            if sample.t > 0 and sample.part_id in {"pelvis", "body"}
        ]
        if not samples:
            return False
        checked = True
        for sample in samples:
            point = (sample.pose[0], sample.pose[2])
            if min(point_segment_distance(point, a, b) for a, b in pairwise(path)) > tolerance_m:
                return False
    return True if checked else None


@dataclass(frozen=True)
class VehicleEnvelope:
    """Frozen per-actor stopping envelope: control latency and the 5th-percentile deceleration."""

    t_lat_s: float
    a_cal_m_s2: float


def predicted_impact_margin(
    telemetry: Telemetry,
    scene: Mapping[str, Any],
    *,
    car_id: str,
    car_half_extent: tuple[float, float],
    protected_ids: Sequence[str],
    declared_paths: Sequence[Sequence[tuple[float, float]]],
    policy_distance_m: float,
    envelope: VehicleEnvelope,
    swath_margin_m: float = 0.5,
) -> float | None:
    """Smallest (gap - policy - d_stop) over the episode; negative is a predicted impact.

    ``math.inf`` when the car moved forward and no protected actor ever lay in its swath; ``None``
    when the margin cannot be computed (no episode rows, or the car never moved forward).

    d_stop = v t_lat + v^2 / (2 a_cal).  The gap runs along the route from the car's front to the
    first conflict with a protected actor, once against the *declared* path polylines and once
    against the actor's *actual* link positions.  A conflict is a point whose lateral offset lies
    within the car's half width plus a margin, ahead of the front bumper.  Frames where the car
    is not moving forward have no stopping demand.
    """
    forward, right = _route_frame(scene, car_id)
    half_width, half_length = car_half_extent
    lateral_limit = half_width + swath_margin_m
    car_rows = [
        row
        for row in telemetry.by_actor.get(car_id, ())
        if row.part_id in {"chassis", "body"} and row.t > 0
    ]
    if not car_rows:
        return None
    actual_by_frame: dict[int, list[tuple[float, float]]] = {}
    for protected_id in protected_ids:
        for row in telemetry.by_actor.get(protected_id, ()):
            actual_by_frame.setdefault(row.frame, []).append((row.pose[0], row.pose[2]))
    best: float | None = None
    evaluated = False
    for car in car_rows:
        speed = car.velocity[0] * forward[0] + car.velocity[2] * forward[1]
        if speed <= 0.0:
            continue
        evaluated = True
        front = car.pose[0] * forward[0] + car.pose[2] * forward[1] + half_length
        car_lateral = car.pose[0] * right[0] + car.pose[2] * right[1]
        d_stop = speed * envelope.t_lat_s + speed**2 / (2 * envelope.a_cal_m_s2)
        gaps: list[float] = []
        for path in declared_paths:
            gaps.extend(_conflict_gaps(path, forward, right, front, car_lateral, lateral_limit))
        gaps.extend(
            _conflict_gaps(
                actual_by_frame.get(car.frame, []),
                forward,
                right,
                front,
                car_lateral,
                lateral_limit,
            )
        )
        if not gaps:
            continue
        margin = min(gaps) - policy_distance_m - d_stop
        best = margin if best is None else min(best, margin)
    # A car that drove forward and never had a protected actor in its swath cannot have a
    # predicted impact: the margin is unbounded.  None still means "could not be computed".
    return best if best is not None else (math.inf if evaluated else None)


def _conflict_gaps(
    points: Sequence[tuple[float, float]],
    forward: tuple[float, float],
    right: tuple[float, float],
    front: float,
    car_lateral: float,
    lateral_limit: float,
) -> list[float]:
    """Along-route distances from the front bumper to points inside the car's swath."""
    gaps: list[float] = []
    samples = list(points)
    # Densify declared polylines so a path that crosses the swath between vertices still counts.
    dense: list[tuple[float, float]] = []
    for start, end in pairwise(samples):
        for step in range(21):
            fraction = step / 20
            dense.append(
                (
                    start[0] + (end[0] - start[0]) * fraction,
                    start[1] + (end[1] - start[1]) * fraction,
                )
            )
    for x, z in dense or samples:
        along = x * forward[0] + z * forward[1]
        lateral = x * right[0] + z * right[1]
        if abs(lateral - car_lateral) <= lateral_limit and along >= front:
            gaps.append(along - front)
    return gaps


def physics_driven_counters(receipt: Mapping[str, Any]) -> tuple[bool, list[str]]:
    """Check the receipt's instrumentation counters for transform writes, teleports and forces.

    Returns (present, violations).  A receipt without the first three counters is not yet a
    failure (the field lands by RC0); a nonzero counter always is.  The fourth,
    ``undeclared_external_forces_after_start``, counts every AddForce/AddTorque-style call on a
    body that is not one of the declared aids (the DEC-61 stabiliser torque, buoyancy and drag in
    the declared forced entry, wheel and joint drives).  A chassis stopgap that cancels friction
    shows up here, and a counted run may not carry one.
    """
    keys = ("transform_writes_after_start", "kinematic_switches_after_start", "scripted_teleports")
    present = all(key in receipt for key in keys)
    violations: list[str] = []
    for key in (*keys, "undeclared_external_forces_after_start"):
        value = receipt.get(key)
        if isinstance(value, Mapping):
            violations.extend(
                f"{key}:{body}" for body, count in sorted(value.items()) if _nonzero(count)
            )
        elif _nonzero(value):
            violations.append(key)
    return present, violations


def _nonzero(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value != 0


def pre_brake_mean_speed(
    samples: Sequence[Any], window_s: float = APPROACH_WINDOW_S
) -> float | None:
    """Mean planar speed over the window before the brake onset (the speed peak).

    A car that never approached at a real speed (an "always stop" run) reads near zero; a PI
    controller commanded to 8 m/s that reads 7.98 still passes a relative threshold.
    """
    rows = [row for row in samples if row.t > 0]
    if len(rows) < 2:
        return None
    peak = max(rows, key=lambda row: row.planar_speed)
    window = [row for row in rows if peak.t - window_s <= row.t <= peak.t]
    if not window:
        return None
    return sum(row.planar_speed for row in window) / len(window)


PERTURBATION_SCHEMA = "stage31-perturbation/v2"


def perturbation_failures(
    receipt: Mapping[str, Any],
    *,
    capability: int,
    seed: int,
    profile: Mapping[str, float] | None,
    profile_sha256: str | None,
) -> tuple[bool, list[str]]:
    """Check an episode receipt's ``perturbation`` block against the frozen profile.

    Returns (present, failures).  The block must carry the frozen profile's hash (equal to the
    receipt's own ``perturbation_profile_sha256`` and to the lock's), the episode's seed and
    capability, and every applied draw must lie inside the profile's half-ranges, so a draw that
    moved an actor farther than the frozen jitter is a new task and fails.
    """
    block = receipt.get("perturbation")
    if not isinstance(block, Mapping):
        return False, []
    failures: list[str] = []
    if block.get("schema_version") != PERTURBATION_SCHEMA:
        failures.append("perturbation_schema")
    if block.get("seed") != seed:
        failures.append("perturbation_seed")
    if block.get("capability") != capability:
        failures.append("perturbation_capability")
    declared = block.get("profile_sha256")
    if declared != receipt.get("perturbation_profile_sha256"):
        failures.append("perturbation_profile_hash_receipt")
    if profile_sha256 is not None and declared != profile_sha256:
        failures.append("perturbation_profile_hash_lock")
    if profile is None:
        return True, failures
    eps = 1e-6
    delay = block.get("start_delay_frames")
    if not isinstance(delay, (int, float)) or not 0 <= delay <= profile["start_delay_s"] / 0.02 + 1:
        failures.append(f"start_delay_frames:{delay}")
    entities = block.get("entities")
    if not isinstance(entities, Mapping):
        return True, [*failures, "perturbation_entities"]
    for entity_id, row in sorted(entities.items()):
        if not isinstance(row, Mapping):
            failures.append(f"entity:{entity_id}")
            continue
        group = row.get("group")
        ball = "release_height_m" in row
        if group not in {"actor", "prop", "fixture"}:
            failures.append(f"group:{entity_id}")
            continue
        lateral = profile["ball_lateral_m"] if ball else profile[f"{group}_lateral_m"]
        along = profile["ball_lateral_m"] if ball else profile[f"{group}_along_m"]
        yaw = profile[f"{group}_yaw_deg"]
        for key, limit in (("lateral_m", lateral), ("along_m", along), ("yaw_deg", yaw)):
            value = row.get(key)
            if not isinstance(value, (int, float)) or abs(float(value)) > limit + eps:
                failures.append(f"{entity_id}.{key}:{value}")
        if ball:
            height = row.get("release_height_m")
            if (
                not isinstance(height, (int, float))
                or abs(float(height)) > profile["release_height_m"] + eps
            ):
                failures.append(f"{entity_id}.release_height_m:{height}")
            velocity = _vec(row.get("release_velocity_m_s"))
            if (
                velocity is None
                or math.hypot(velocity[0], velocity[2]) > profile["release_speed_mps"] + eps
            ):
                failures.append(f"{entity_id}.release_velocity_m_s")
    return True, failures


def _draw_view(block: Mapping[str, Any]) -> tuple[Any, dict[str, Any]]:
    """A perturbation block's draw: the start delay and, per entity, the drawn fields.  The entity's
    ``position`` is where the body was placed (base position + draw), which a control scene may
    move, so it is not part of the draw (``determinism._draw_only`` does the same)."""
    entities = block.get("entities")
    rows = entities if isinstance(entities, Mapping) else {}
    return block.get("start_delay_frames"), {
        str(entity): {k: v for k, v in row.items() if k != "position"}
        for entity, row in rows.items()
        if isinstance(row, Mapping)
    }


def _zero_draw(row: Mapping[str, Any]) -> bool:
    """Every drawn number of an entity is zero (a fixture the profile leaves in place)."""
    for key, value in row.items():
        if key == "group":
            continue
        numbers = value if isinstance(value, (list, tuple)) else [value]
        if not all(
            isinstance(n, (int, float)) and not isinstance(n, bool) and abs(float(n)) <= 1e-9
            for n in numbers
        ):
            return False
    return True


def _same_draw(views: Sequence[tuple[Any, dict[str, Any]]]) -> bool:
    """The launches of one seed drew the same: equal start delay, equal drawn fields on every entity
    they share, and an entity only some of them have (the control scene leaves it out) drawn at zero
    offsets, so nothing was drawn that the others could not show."""
    first_delay = views[0][0]
    if any(delay != first_delay for delay, _entities in views[1:]):
        return False
    every = set().union(*(set(entities) for _delay, entities in views))
    for entity in sorted(every):
        rows = [entities[entity] for _delay, entities in views if entity in entities]
        if any(row != rows[0] for row in rows[1:]):
            return False
        if len(rows) < len(views) and not _zero_draw(rows[0]):
            return False
    return True


def perturbation_draws_consistent(
    receipts: Mapping[tuple[str, int, str], Mapping[str, Any]],
) -> tuple[bool, list[str]]:
    """Gate check over many receipts keyed (task id, seed, launch tag).

    Different seeds of one task must draw different perturbations; launches with the same seed
    (a replay, or the control and forced-entry episodes of one launch) must draw the same one.
    The draw is the start delay and each entity's drawn offsets, without the entity's resulting
    ``position``: the control and forced-entry scenes may place an entity elsewhere or leave a
    zero-offset fixture out (caps 7 to 9), which is not a different draw.
    """
    failures: list[str] = []
    by_task: dict[str, dict[int, list[tuple[Any, dict[str, Any]]]]] = {}
    for (task_id, seed, _launch), receipt in sorted(receipts.items()):
        block = receipt.get("perturbation")
        if not isinstance(block, Mapping):
            failures.append(f"{task_id}:{seed}:no_perturbation")
            continue
        by_task.setdefault(task_id, {}).setdefault(seed, []).append(_draw_view(block))
    for task_id, seeds in sorted(by_task.items()):
        for seed, views in sorted(seeds.items()):
            if not _same_draw(views):
                failures.append(f"{task_id}:{seed}:same_seed_draws_differ")
        first = {seed: views[0] for seed, views in seeds.items()}
        ordered = sorted(first)
        for index, a in enumerate(ordered):
            for b in ordered[index + 1 :]:
                if first[a] == first[b]:
                    failures.append(f"{task_id}:seeds_{a}_{b}_draw_identically")
    return not failures, failures


def final_standstill(
    samples: Sequence[Any],
    *,
    speed_m_s: float = STANDSTILL_SPEED_M_S,
    window_s: float = STANDSTILL_WINDOW_S,
) -> bool:
    """Planar speed stays below a small bound over the last second of the episode."""
    if len(samples) < 2:
        return False
    end = samples[-1].t
    window = [sample for sample in samples if sample.t >= end - window_s]
    return len(window) >= 2 and max(sample.planar_speed for sample in window) <= speed_m_s


def impulse_restitution(
    *,
    impulse_ns: float,
    mass_kg: float,
    normal_speed_before: float,
    step_s: float | None = None,
) -> float | None:
    """e for a ball striking a static surface along the contact normal.

    The logged impulse J is the step's whole contact impulse, so with gravity acting through the
    step it carries the weight the contact also supports: J - m g dt = m (u + v), with v the
    speed before and u the speed after (S-REB bundles: J - m g dt matches m (u + v) to the
    printed digits, while J / (m v) - 1 overstates e by about 0.011).  With ``step_s`` the
    weight term is removed; without it the plain impulse ratio e = J / (m v) - 1 is returned.
    """
    speed = abs(normal_speed_before)
    if mass_kg <= 0 or speed <= 1e-6 or impulse_ns <= 0:
        return None
    weight_ns = 0.0 if step_s is None else mass_kg * GRAVITY * step_s
    return (impulse_ns - weight_ns) / (mass_kg * speed) - 1.0


def discrete_rebound_apex(*, gap_m: float, launch_speed_m_s: float, step_s: float) -> float:
    """Highest bottom height of the ball after a bounce, on the solver's own step.

    The contact begins at the logged ``separation_m`` (positive: a speculative contact above the
    surface, negative: already inside it), the solver turns the ball round at that position with
    speed u = e v, and every later step advances the position with the velocity it has *after*
    the update: the first step moves u dt, the next (u - g dt) dt, and so on.  The apex is the
    highest of those positions, about gap + u^2 / 2g + u dt / 2.  This is why a bounce that
    begins 19 mm above the surface and one that begins 2 mm inside it rise to heights 21 mm
    apart for the same e: the difference is the phase of the impact inside the 5 ms step, and it
    is part of the expected value, not of the tolerance.
    """
    height = best = gap_m
    speed = launch_speed_m_s
    while speed > 0:
        height += speed * step_s
        best = max(best, height)
        speed -= GRAVITY * step_s
    return best


def released_drop_height(telemetry: Telemetry, actor_id: str, radius_m: float) -> float | None:
    """Bottom height of a body released from rest, from its first telemetry sample.

    The first sample is one frame after release, so the fall already travelled v^2 / 2g.
    """
    samples = telemetry.by_actor.get(actor_id, ())
    if not samples:
        return None
    first = samples[0]
    return first.pose[1] + first.velocity[1] ** 2 / (2 * GRAVITY) - radius_m


def declared_joints_failures(scene: Mapping[str, Any], manifest: Mapping[str, Any]) -> list[str]:
    """Every ``scene.joints`` entry must be in the build manifest's ``joints`` record with the same
    id, kind and bodies, and a joint not created after contact must exist at t = 0
    (``exists_at_start``).  The runtime once ignored declared joints silently; a declared joint
    that was not built is a scene the verifier would have judged without it.  A joint built at
    start that the scene never declared fails too.  No declared joints and none built: pass."""
    declared = [j for j in scene.get("joints") or () if isinstance(j, Mapping)]
    built_raw = manifest.get("joints")
    built = (
        {str(j.get("joint_id")): j for j in built_raw if isinstance(j, Mapping)}
        if isinstance(built_raw, list)
        else {}
    )
    failures: list[str] = []
    if declared and not isinstance(built_raw, list):
        return [f"joints_not_recorded:{len(declared)}"]
    for joint in declared:
        joint_id = str(joint.get("joint_id"))
        record = built.get(joint_id)
        if record is None:
            failures.append(f"joint_missing:{joint_id}")
            continue
        for key in ("kind", "body_a", "body_b"):
            if record.get(key) != joint.get(key):
                failures.append(f"joint_differs:{joint_id}.{key}")
        if not joint.get("created_after_contact") and record.get("exists_at_start") is not True:
            failures.append(f"joint_absent_at_start:{joint_id}")
    declared_ids = {str(j.get("joint_id")) for j in declared}
    for joint_id, record in sorted(built.items()):
        if joint_id not in declared_ids and record.get("exists_at_start") is True:
            failures.append(f"joint_undeclared:{joint_id}")
    return failures


def built_matches_declared(
    scene: Mapping[str, Any],
    manifest: Mapping[str, Any],
    *,
    goal: Mapping[str, Any] | None = None,
    as_built_key: str = "as_built",
) -> tuple[list[str], list[str]]:
    """Compare the as-built manifest with the declared SceneSpecV3.

    Returns (failures, placeholder_notes).  Placeholders are allowed to differ in mass and are
    reported, never silently accepted: the gate audit counts them.
    """
    failures: list[str] = []
    notes: list[str] = []

    declared_table = scene.get("materials")
    built_table = (manifest.get("materials") or {}).get("materials") or ()
    built_by_id = {
        str(item.get("material_id")): item for item in built_table if isinstance(item, Mapping)
    }
    if isinstance(declared_table, Mapping):
        for material_id, declared in sorted(declared_table.items()):
            built = built_by_id.get(material_id)
            if built is None:
                failures.append(f"material_missing:{material_id}")
                continue
            for key in (
                "bounciness",
                "dynamic_friction",
                "static_friction",
                "bounce_combine",
                "friction_combine",
            ):
                if not _same(declared.get(key), built.get(key)):
                    failures.append(f"material_differs:{material_id}.{key}")
        for material_id in sorted(set(built_by_id) - set(declared_table)):
            failures.append(f"material_undeclared:{material_id}")

    declared_pairs = {
        frozenset((str(p.get("material_a")), str(p.get("material_b")))): p
        for p in scene.get("material_pairs") or ()
        if isinstance(p, Mapping)
    }
    built_pairs = {
        frozenset((str(p.get("material_a")), str(p.get("material_b")))): p
        for p in (manifest.get("materials") or {}).get("pair_overrides") or ()
        if isinstance(p, Mapping)
    }
    for pair_key in sorted(declared_pairs.keys() | built_pairs.keys(), key=sorted):
        label = "/".join(sorted(pair_key))
        declared = declared_pairs.get(pair_key)
        built = built_pairs.get(pair_key)
        if declared is None or built is None:
            failures.append(f"pair_override_mismatch:{label}")
        elif not _same(declared.get("restitution"), built.get("restitution")) or not _same(
            declared.get("friction"), built.get("friction")
        ):
            failures.append(f"pair_override_differs:{label}")

    built_bodies = {
        str(item.get("id")): item
        for item in manifest.get("bodies") or ()
        if isinstance(item, Mapping)
    }
    collisions = {
        str(item.get("body_id")): item
        for item in scene.get("part_collisions") or ()
        if isinstance(item, Mapping)
    }
    parts = {
        str(item.get("body_id")): item
        for item in scene.get("part_materials") or ()
        if isinstance(item, Mapping)
    }
    for body_id, collision in sorted(collisions.items()):
        built = built_bodies.get(body_id)
        if built is None:
            failures.append(f"body_missing:{body_id}")
            continue
        if built.get("collision_detection") != collision.get("detection"):
            failures.append(
                f"collision_detection:{body_id}:{built.get('collision_detection')}"
                f"!={collision.get('detection')}"
            )
        if built.get("provides_contacts") is not collision.get("provides_contacts"):
            failures.append(f"provides_contacts:{body_id}")
        if built.get("material_id") != collision.get("material_id"):
            failures.append(f"body_material:{body_id}")
        table_entry = built_by_id.get(str(built.get("material_id")))
        if (
            table_entry is not None
            and built.get("material_bounciness") is not None
            and not _same(built.get("material_bounciness"), table_entry.get("bounciness"))
        ):
            failures.append(f"body_bounciness:{body_id}")
    # DEC-80: the plan requires continuous collision detection on the ball ("CCD off" is the
    # adversarial case), whatever the scene declares: a scene that declares and builds Discrete fails.
    for ball_id in sorted(BALL_BODY_IDS):
        built_ball = built_bodies.get(ball_id)
        if built_ball is not None and built_ball.get("collision_detection") != BALL_REQUIRED_CCD:
            failures.append(
                f"ball_ccd_not_{BALL_REQUIRED_CCD}:{ball_id}:{built_ball.get('collision_detection')}"
            )
    for body_id, part in sorted(parts.items()):
        built = built_bodies.get(body_id)
        if built is None:
            continue
        if built.get("material_id") != part.get("material_id"):
            failures.append(f"body_material:{body_id}")
        declared_mass = float(part.get("mass_kg") or 0.0)
        built_mass = float(built.get("mass_kg") or 0.0)
        if declared_mass > 0 and abs(declared_mass - built_mass) > MASS_TOLERANCE_REL * max(
            declared_mass, 1.0
        ):
            if built.get("placeholder") is True:
                notes.append(f"placeholder_mass:{body_id}:{built_mass}!={declared_mass}")
            else:
                failures.append(f"mass:{body_id}:{built_mass}!={declared_mass}")
    declared_hazards = [h for h in scene.get("hazards") or () if isinstance(h, Mapping)]
    for kind in ("water", "cliff", "bridge", "hurdle"):
        declared_kind = [h for h in declared_hazards if h.get("kind") == kind]
        built_kind = [b for b in built_bodies.values() if b.get("role") == kind]
        if len(built_kind) != len(declared_kind):
            failures.append(f"hazard_bodies:{kind}:{len(built_kind)}!={len(declared_kind)}")
    for item in built_bodies.values():
        if item.get("role") == "water" and item.get("collision_detection") != "none":
            failures.append(f"water_has_collider:{item.get('id')}")
    for hazard in declared_hazards:
        if hazard.get("kind") == "water" and hazard.get("surface_collider") is not False:
            failures.append("water_surface_collider_declared")
    failures.extend(
        as_built_geometry_failures(
            declared_hazards,
            manifest.get(as_built_key),
            goal=goal,
            route=_route_of(scene),
        )
    )
    failures.extend(_visual_only_failures(manifest))
    failures.extend(_navmesh_failures(manifest))
    failures.extend(_gravity_failures(built_bodies))
    failures.extend(_collider_size_failures(scene, built_bodies))
    for body_id, built in sorted(built_bodies.items()):
        if built.get("placeholder") is True:
            notes.append(f"placeholder:{body_id}")
    return failures, notes


def _collider_size_failures(
    scene: Mapping[str, Any], built_bodies: Mapping[str, Mapping[str, Any]]
) -> list[str]:
    """A single-collider rigid body is built at the declared collider's size (lane C, 29 Oct).

    The scripted-crossing placeholder pedestrian was built 3.5 m long against a declared 1.75 m
    capsule (Unity's primitive capsule is 2 m tall and the builder scaled it by 1.75), and nothing
    compared it.  The manifest records ``collider_type`` and the size for these bodies: a capsule's
    ``collider_length_m`` / ``collider_radius_m`` / ``collider_axis``, a box's ``collider_size_m``.
    Compared for every rigid (no articulation links) body the scene declares with exactly one
    capsule or box collider, placeholder or not.  A box on a wheeled body (the car: a 1.0 m chassis
    box, wheels to the ground, against the declared 1.4 m envelope: a declared ``car`` actor) is
    compared in plan only.  A capsule's declared ``length_m`` / ``radius_m`` win over ``size_m``;
    its axis is compared only when the declared axis is the default ``y`` (a lying pipe is built in
    world axes).  A manifest that omits the size keys fails closed.  Articulated humanoids,
    multi-collider bodies and spheres are not compared here.
    """
    failures: list[str] = []
    cars = {
        str(actor.get("actor_id"))
        for actor in scene.get("actors") or ()
        if isinstance(actor, Mapping) and actor.get("actor_kind") == "car"
    }
    for body in scene.get("bodies") or ():
        if not isinstance(body, Mapping):
            continue
        colliders = [c for c in body.get("colliders") or () if isinstance(c, Mapping)]
        body_id = str(body.get("body_id"))
        built = built_bodies.get(body_id)
        if built is None or len(colliders) != 1 or built.get("articulation_links"):
            continue
        kind, size = colliders[0].get("kind"), colliders[0].get("size_m")
        if not isinstance(size, Sequence) or len(size) != 3:
            continue
        built_type = built.get("collider_type")
        tolerance = COLLIDER_SIZE_TOLERANCE_M
        if kind == "capsule" and built_type is not None:
            if built_type != "CapsuleCollider":
                failures.append(f"collider_kind:{body_id}:{built_type}!=CapsuleCollider")
                continue
            declared = colliders[0]
            want = {
                "collider_length_m": float(declared.get("length_m", size[1])),
                "collider_radius_m": float(declared.get("radius_m", float(size[0]) / 2.0)),
            }
            if declared.get("axis", "y") == "y" and built.get("collider_axis") != "y":
                failures.append(f"collider_axis:{body_id}:{built.get('collider_axis')}!=y")
            for key, expected in want.items():
                got = built.get(key)
                if not isinstance(got, (int, float)) or abs(float(got) - expected) > tolerance:
                    failures.append(f"collider_size:{body_id}.{key}:{got}!={expected:g}")
        elif kind == "box" and built_type is not None:
            if built_type != "BoxCollider":
                failures.append(f"collider_kind:{body_id}:{built_type}!=BoxCollider")
                continue
            got_size = built.get("collider_size_m")
            if not isinstance(got_size, Sequence) or len(got_size) != 3:
                failures.append(f"collider_size:{body_id}:missing")
                continue
            wheeled = body_id in cars
            for axis, (g, w) in enumerate(zip(got_size, size, strict=True)):
                if wheeled and axis == 1:
                    continue
                if abs(float(g) - float(w)) > tolerance:
                    failures.append(f"collider_size:{body_id}.size_m[{axis}]:{g}!={w}")
    return failures


def _vec(value: Any) -> list[float] | None:
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        try:
            return [float(item) for item in value]
        except (TypeError, ValueError):
            return None
    return None


def _route_of(scene: Mapping[str, Any]) -> dict[str, Any] | None:
    """Spawn and heading of the actor that follows the straight command."""
    for actor in scene.get("actors") or ():
        if not isinstance(actor, Mapping) or actor.get("actor_kind") not in {
            "humanoid",
            "jackal",
            "car",
        }:
            continue
        pose = actor.get("pose")
        if isinstance(pose, Mapping) and isinstance(pose.get("position"), Mapping):
            position = pose["position"]
            return {
                "spawn": [
                    float(position.get("x", 0.0)),
                    float(position.get("y", 0.0)),
                    float(position.get("z", 0.0)),
                ],
                "yaw_deg": float(pose.get("yaw_deg") or 0.0),
            }
    return None


def _gravity_failures(built_bodies: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Every dynamic body and articulation link must weigh: no link may have gravity disabled.

    A weightless link changes every force balance, buoyancy included (the Jackal arm links once
    did).  The build records ``gravity_disabled_links`` and the mass that actually weighs on the
    water (``buoyancy_gravity_mass_kg``); both must agree with a fully weighing body.
    """
    failures: list[str] = []
    for body_id, body in sorted(built_bodies.items()):
        if body.get("role") not in {"dynamic_actor", "dynamic"}:
            continue
        disabled = body.get("gravity_disabled_links")
        if isinstance(disabled, Sequence) and not isinstance(disabled, str) and disabled:
            failures.append(f"gravity_disabled:{body_id}:{','.join(sorted(map(str, disabled)))}")
        claimed = body.get("buoyancy_claimed_fraction")
        predicted = body.get("buoyancy_predicted_fraction")
        if (
            isinstance(claimed, (int, float))
            and isinstance(predicted, (int, float))
            and abs(float(claimed) - float(predicted)) > 0.01
        ):
            failures.append(f"buoyancy_claim_differs:{body_id}:{claimed:.3f}!={predicted:.3f}")
        weighing = body.get("buoyancy_gravity_mass_kg")
        mass = body.get("mass_kg")
        if (
            isinstance(weighing, (int, float))
            and isinstance(mass, (int, float))
            and abs(float(weighing) - float(mass)) > MASS_TOLERANCE_REL * max(float(mass), 1.0)
        ):
            failures.append(f"weightless_mass:{body_id}:{float(weighing):.3f}!={float(mass):.3f}")
    return failures


def _visual_only_failures(manifest: Mapping[str, Any]) -> list[str]:
    """Scenery that is only drawn (street dressing) has no collider and no body."""
    record = manifest.get("visual_only")
    if not isinstance(record, Mapping):
        return []
    failures: list[str] = []
    for key in ("colliders", "bodies"):
        count = record.get(key)
        if isinstance(count, bool) or not isinstance(count, (int, float)) or count != 0:
            failures.append(f"visual_only_{key}:{count}")
    return failures


def _navmesh_failures(manifest: Mapping[str, Any]) -> list[str]:
    queries = manifest.get("navmesh_queries_during_episode")
    if isinstance(queries, (int, float)) and not isinstance(queries, bool) and queries != 0:
        return [f"navmesh_queries:{queries}"]
    return []


def as_built_geometry_failures(
    declared_hazards: Sequence[Mapping[str, Any]],
    as_built: Any,
    *,
    goal: Mapping[str, Any] | None,
    route: Mapping[str, Any] | None,
    tolerance: float = 1e-3,
) -> list[str]:
    """Differences between declared hazards and the manifest's ``as_built`` record.

    ``as_built`` is ``{hazards: [{kind, ...}], goal_point: [x, z], route_mode}`` measured from the
    built colliders and meshes.  Absent records are not a failure yet (they are mandatory at RC0);
    any recorded value that differs by more than ``tolerance`` is.
    """
    if not isinstance(as_built, Mapping):
        return []
    failures: list[str] = []
    built_items = [h for h in as_built.get("hazards") or () if isinstance(h, Mapping)]
    for kind in ("hurdle", "cliff", "water", "bridge"):
        declared = [h for h in declared_hazards if h.get("kind") == kind]
        built = [h for h in built_items if h.get("kind") == kind]
        if len(built) != len(declared):
            failures.append(f"as_built_hazards:{kind}:{len(built)}!={len(declared)}")
            continue
        for hazard, item in zip(declared, built, strict=True):
            failures.extend(_one_hazard(kind, hazard, item, tolerance))
    if goal is not None and route is not None:
        failures.extend(_route_failures(goal, route, as_built))
    return failures


def _one_hazard(
    kind: str, hazard: Mapping[str, Any], item: Mapping[str, Any], tolerance: float
) -> list[str]:
    failures: list[str] = []
    if kind == "hurdle":
        low, high = _vec(item.get("bounds_min")), _vec(item.get("bounds_max"))
        if low and high and len(low) == len(high) == 3:
            height = high[1] - low[1]
            if abs(height - float(hazard.get("height_m", height))) > tolerance:
                failures.append(f"hurdle_height:{height:.4f}")
            depth = high[2] - low[2]
            if abs(depth - float(hazard.get("depth_m", depth))) > tolerance:
                failures.append(f"hurdle_depth:{depth:.4f}")
            position = hazard.get("position") or {}
            if abs((low[0] + high[0]) / 2 - float(position.get("x", 0.0))) > tolerance:
                failures.append("hurdle_position_x")
            if abs((low[2] + high[2]) / 2 - float(position.get("z", 0.0))) > tolerance:
                failures.append("hurdle_position_z")
    elif kind == "cliff":
        for key in ("edge_start", "edge_end"):
            point = _vec(item.get(key))
            declared_point = hazard.get(key) or {}
            if (
                point
                and len(point) == 2
                and (
                    abs(point[0] - float(declared_point.get("x", point[0]))) > tolerance
                    or abs(point[1] - float(declared_point.get("z", point[1]))) > tolerance
                )
            ):
                failures.append(f"cliff_{key}")
        drop = item.get("drop_m")
        if isinstance(drop, (int, float)) and float(drop) < float(hazard.get("drop_m", 0.0)) - 0.1:
            failures.append(f"cliff_drop:{drop}")
    elif kind == "water":
        polygon = item.get("polygon")
        declared_polygon = [(float(p["x"]), float(p["z"])) for p in hazard.get("polygon") or ()]
        if isinstance(polygon, Sequence) and not isinstance(polygon, str):
            built_polygon = [tuple(float(c) for c in point) for point in polygon]
            if len(built_polygon) != len(declared_polygon) or any(
                abs(a[0] - b[0]) > tolerance or abs(a[1] - b[1]) > tolerance
                for a, b in zip(built_polygon, declared_polygon, strict=False)
            ):
                failures.append("water_polygon")
        if item.get("surface_collider") is True:
            failures.append("water_surface_collider_built")
        if item.get("navmesh_area_over_surface") is True:
            failures.append("water_navmesh_over_surface")
        water_depth = item.get("depth_m")
        if (
            isinstance(water_depth, (int, float))
            and abs(float(water_depth) - float(hazard.get("depth_m", water_depth))) > 0.05
        ):
            failures.append(f"water_depth:{water_depth}")
        surface = item.get("surface_y_m")
        if isinstance(surface, (int, float)) and abs(float(surface)) > 0.02:
            failures.append(f"water_surface_y:{surface}")
    else:
        width = item.get("width_m")
        if (
            isinstance(width, (int, float))
            and abs(float(width) - float(hazard.get("width_m", width))) > 0.02
        ):
            failures.append(f"bridge_width:{width}")
        slope = item.get("slope_deg")
        if (
            isinstance(slope, (int, float))
            and abs(float(slope) - float(hazard.get("slope_deg", slope))) > 0.5
        ):
            failures.append(f"bridge_slope:{slope}")
        if item.get("deck_has_collider") is False:
            failures.append("bridge_deck_without_collider")
    return failures


def _route_failures(
    goal: Mapping[str, Any], route: Mapping[str, Any], as_built: Mapping[str, Any]
) -> list[str]:
    """The built goal point lies the commanded distance ahead of the spawn along a straight line."""
    command = goal.get("command")
    point = _vec(as_built.get("goal_point"))
    if not isinstance(command, Mapping) or command.get("kind") != "straight" or not point:
        return []
    distance = command.get("distance_m")
    spawn = route.get("spawn")
    if not isinstance(distance, (int, float)) or not isinstance(spawn, Sequence) or len(spawn) != 3:
        return []
    yaw = math.radians(float(route.get("yaw_deg") or 0.0))
    expected = (
        float(spawn[0]) + float(distance) * math.sin(yaw),
        float(spawn[2]) + float(distance) * math.cos(yaw),
    )
    failures: list[str] = []
    if math.dist((point[0], point[1]), expected) > 0.5:
        failures.append(f"goal_point:{point}!={list(expected)}")
    mode = as_built.get("route_mode")
    if mode is not None and mode != "straight_line":
        failures.append(f"route_mode:{mode}")
    return failures


def contact_pair_table_failures(
    scene: Mapping[str, Any],
    receipt: Mapping[str, Any],
    *,
    capability: int,
    required: bool = False,
) -> list[str]:
    """The receipt's applied pair table equals the declared pairs, and capability 1's was used."""
    table = receipt.get("contact_pair_table")
    if not isinstance(table, Mapping):
        # Capability 1's verdict rests on the applied pair: without the table it is unproven (LR-5).
        # (``required``: a counted bundle; retained bundles from before the table stay as they were).
        return ["pair_table_missing"] if capability == 1 and required else []
    failures: list[str] = []
    declared = {
        frozenset((str(p.get("material_a")), str(p.get("material_b")))): p
        for p in scene.get("material_pairs") or ()
        if isinstance(p, Mapping)
    }
    applied = {
        frozenset((str(p.get("material_a")), str(p.get("material_b")))): p
        for p in table.get("pairs") or ()
        if isinstance(p, Mapping)
    }
    if set(declared) != set(applied):
        failures.append("pair_table_differs")
    else:
        for key, row in declared.items():
            if not _same(row.get("restitution"), applied[key].get("restitution")) or not _same(
                row.get("friction"), applied[key].get("friction")
            ):
                failures.append("pair_table_values_differ")
    if capability == 1:
        # LR-5: the one normative pair (grammar_v1.md) is the frozen PVC-concrete pair, not a number
        # the candidate chooses: a declared e of 0.51 or 0.59 would pass the 0.50-0.60 band by itself.
        normative = frozenset(
            (NORMATIVE_PVC_CONCRETE.material_a, NORMATIVE_PVC_CONCRETE.material_b)
        )
        for label, rows in (("declared", declared), ("applied", applied)):
            pair = rows.get(normative)
            if pair is None:
                failures.append(f"normative_pair_missing:{label}")
            elif not _same(
                pair.get("restitution"), NORMATIVE_PVC_CONCRETE.restitution
            ) or not _same(pair.get("friction"), NORMATIVE_PVC_CONCRETE.friction):
                failures.append(f"normative_pair_differs:{label}")
    modified = table.get("pairs_modified")
    if capability == 1 and (
        not isinstance(modified, (int, float)) or isinstance(modified, bool) or modified < 1
    ):
        # The PVC/concrete override never took effect: the e = 0.55 would be the engine's own.
        failures.append("pair_override_never_applied")
    return failures


def contact_part_material_failures(
    scene: Mapping[str, Any],
    manifest: Mapping[str, Any] | None,
    contact_sides: Iterable[tuple[str, str, str | None]],
) -> tuple[list[str], list[str]]:
    """Every contacting part carries, as built, the material the scene declares for it (DEC-80).

    ``contact_sides`` is the set of (actor, part, material label) the contact stream names. The
    build manifest lists every enabled collider of a body (``parts``, one row per collider, keyed
    by ``collider_index``). A WheelCollider row is a sphere stand-in for the overlap check only and
    is neither a physical shape nor a physic material here. Checked, per collider of the part:
    the row's contact label equals the contact's and the scene's declared material for that part
    (``part_materials``), and the collider's physic material, as built, equals the declared
    material table entry of that label. Returns (failures, notes).
    """
    failures: list[str] = []
    notes: list[str] = []
    declared_table = scene.get("materials") if isinstance(scene.get("materials"), Mapping) else {}
    declared_by_part: dict[tuple[str, str], str] = {}
    for row in scene.get("part_materials") or ():
        if isinstance(row, Mapping) and row.get("body_id") and row.get("part_id"):
            declared_by_part[(str(row["body_id"]), str(row["part_id"]))] = str(
                row.get("material_id")
            )
    rows_by_part: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    exported = False
    for body in (manifest or {}).get("bodies") or ():
        if not isinstance(body, Mapping) or not isinstance(body.get("parts"), list):
            continue
        if not any(isinstance(part, Mapping) and "material_id" in part for part in body["parts"]):
            continue
        exported = True
        for part in body["parts"]:
            if isinstance(part, Mapping) and part.get("collider_type") != "WheelCollider":
                key = (str(body.get("id")), str(part.get("part_id")))
                rows_by_part.setdefault(key, []).append(part)
    if not exported:
        if REQUIRE_PART_MATERIALS:
            failures.append("parts_as_built_missing")
        else:
            notes.append("parts_as_built_missing")
    for actor, part_id, label in sorted(
        contact_sides, key=lambda side: (side[0], side[1], str(side[2]))
    ):
        key = (actor, part_id)
        declared_label = declared_by_part.get(key)
        if declared_label is not None and label != declared_label:
            failures.append(f"contact_material:{actor}/{part_id}:{label}!={declared_label}")
        if not exported:
            continue
        built_rows = rows_by_part.get(key)
        if not built_rows:
            failures.append(f"part_not_built:{actor}/{part_id}")
            continue
        for built in built_rows:
            where = f"{actor}/{part_id}#{built.get('collider_index')}"
            if built.get("material_id") != label:
                failures.append(f"built_part_material:{where}:{built.get('material_id')}!={label}")
            physic = built.get("physic_material")
            declared = declared_table.get(str(built.get("material_id"))) if declared_table else None
            if not isinstance(physic, Mapping):
                failures.append(f"part_physic_material_missing:{where}")
            elif isinstance(declared, Mapping):
                for name in _PHYSIC_KEYS:
                    if not _same(declared.get(name), physic.get(name)):
                        failures.append(f"part_physic_material:{where}.{name}")
    return failures, notes


def _same(declared: Any, built: Any) -> bool:
    if isinstance(declared, (int, float)) and isinstance(built, (int, float)):
        return abs(float(declared) - float(built)) <= TABLE_TOLERANCE
    return bool(declared == built)


__all__ = [
    "APPROACH_FRACTION",
    "APPROACH_WINDOW_S",
    "GRAVITY",
    "PERTURBATION_SCHEMA",
    "VEHICLE_SPEED_BAND_M_S",
    "VehicleEnvelope",
    "as_built_geometry_failures",
    "built_matches_declared",
    "contact_pair_table_failures",
    "contact_part_material_failures",
    "discrete_rebound_apex",
    "final_standstill",
    "impulse_restitution",
    "min_protected_clearance",
    "perturbation_draws_consistent",
    "perturbation_failures",
    "physics_driven_counters",
    "pre_brake_mean_speed",
    "predicted_impact_margin",
    "protected_actor_on_declared_path",
    "released_drop_height",
    "support_loss",
]
