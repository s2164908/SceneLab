#!/usr/bin/env python3
"""Measure WP8 launches offline: measured TTC_0, a_max, t_lat, closest approach and car-pedestrian contact.

    .venv/bin/python scripts/v4_wp8_measure.py --results RUN_DIR/results.json [--out NEW_FILE]

``results.json`` is the ``isarc27-v4-run-results/v1`` file of ``scripts/v4_run_scene.py`` run on the items of
``scripts/v4_wp8_items.py``.  For every row it reads the launch's evidence directory (``telemetry/actors.csv``: the
``car``/``chassis`` and ``pedestrian``/``pelvis`` rows; ``contacts.jsonl``; ``safety_events.jsonl`` and
``metrics.json`` when there) and reports, per launch (all times on the episode clock of ``actors.csv``, from release
t = 0 on; positions are planar x, z):

* ``ttc0_s``: at the first frame the pedestrian moves (planar speed above 0.05 m/s), the longitudinal distance from
  the car front (chassis z + 2.1 m) to the near edge of the crossing corridor (path z - 0.225 m, the capsule
  radius), over the commanded speed.  ``ttc0_estimate_s`` is the registration's estimate |x_ped|/1.4 + (5 - 2.1)/v.
* ``a_max_m_s2``: mean deceleration while the car's speed falls from 0.9 v_cmd to 0.1 v_cmd (linear interpolation
  between frames).
* ``t_lat_s``: the actuation latency of the registration (WP8-sweep-v1 section 2): from the time ``stop_latched``
  first becomes true in ``safety_events.jsonl`` (a row with ``stop_latched: true``) to the first frame the car's
  speed is more than 0.1 m/s below its speed at that frame.  It is ``null`` when no such row exists, and the frozen
  runtime writes none: its safety_decision rows carry no ``stop_latched`` (only ``metrics.json`` has a final flag,
  ``stop_latched_final``), and their ``gap_m`` / ``stopping_distance_m`` are the safety monitor's, not the car
  controller's, so the latch time cannot be rebuilt from them (the task-8 report says what differs).
  ``t_lat_source`` is ``"stop_latched_event"`` when ``t_lat_s`` is set, else ``null``.
* ``t_ped_to_brake_s``: always reported (when the pedestrian moves and the car brakes): from the pedestrian's first
  moving frame to the first frame the car's speed is more than 0.1 m/s below its speed at that frame.  It includes
  the controller's whole trigger delay; it is NOT the latency ``t_lat_s`` and TTC_phys must not use it.
* ``min_centre_distance_m``: the smallest planar distance between the car and pedestrian rows from release on.
* ``contact`` / ``contact_first_t_s`` / ``contact_relative_speed_m_s``: a ``begin`` row of ``contacts.jsonl`` (not
  ``at_start``) between actors ``car`` and ``pedestrian``; the first one's ``relative_speed``.

``v_cmd`` and the crossing z come from the item's ``meta`` (``v_cmd``, ``crossing_z_m``), else from its goal
(``/command/speed_m_s``) and scene (the ``protected_actor`` hazard path z).  A launch that cannot be measured is
listed with ``status: not_measured`` and a reason; the exit code is then 3.  Prints one
``isarc27-v4-wp8-measure/v1`` document (also written to ``--out``, which must not exist).  No Unity, no model.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scenelab.contracts.common import loads_strict
from scenelab.isarc27_v4.provenance import provenance

SCHEMA_VERSION = "isarc27-v4-wp8-measure/v1"
RESULTS_SCHEMA = "isarc27-v4-run-results/v1"

CAR_ACTOR, CAR_PART = "car", "chassis"
PED_ACTOR, PED_PART = "pedestrian", "pelvis"
CAR_FRONT_M = 2.1  # chassis centre to the car front
CAPSULE_RADIUS_M = 0.225  # the pedestrian capsule's radius; the corridor is one diameter wide
PED_MOVING_M_S = 0.05  # planar speed above which the pedestrian counts as moving
SPEED_DROP_M_S = 0.1  # the brake has started when the speed is this far below its reference
A_HIGH, A_LOW = 0.9, 0.1  # a_max is measured between these fractions of v_cmd
# The frozen crossing trigger (WP8-sweep-v1 section 3.1): the pedestrian starts when the car is within
# v * |x_ped| / PED_PACE_CODE_M_S + TRIGGER_MARGIN_M of it.
PED_PACE_CODE_M_S = 1.4
TRIGGER_MARGIN_M = 5.0

SOURCE_LATCH = "stop_latched_event"
STATUS_MEASURED = "measured"
STATUS_NOT_MEASURED = "not_measured"
EXIT_NOT_MEASURED = 3
ACTOR_COLUMNS = ("frame", "t", "actor_id", "part_id", "pose_x", "pose_z", "vx", "vz")

DEFINITIONS: dict[str, Any] = {
    "car_front_offset_m": CAR_FRONT_M,
    "capsule_radius_m": CAPSULE_RADIUS_M,
    "pedestrian_moving_speed_m_s": PED_MOVING_M_S,
    "speed_drop_m_s": SPEED_DROP_M_S,
    "a_max_fractions_of_v_cmd": [A_HIGH, A_LOW],
    "ttc0": "(path_z - capsule_radius - (car_z + car_front_offset)) / v_cmd at the pedestrian's first moving frame",
    "ttc0_estimate": f"|x_ped| / {PED_PACE_CODE_M_S} + ({TRIGGER_MARGIN_M:g} - car_front_offset) / v_cmd",
    "a_max": "(0.9 - 0.1) * v_cmd / (t at 0.1 v_cmd - t at 0.9 v_cmd), interpolated, from release on",
    "t_lat": (
        "the actuation latency: the first car frame whose speed is below its speed at the frame of the first "
        "safety_events row with stop_latched true, minus 0.1 m/s, minus that row's t; null when no row has "
        f"stop_latched true (the frozen runtime writes none); t_lat_source is {SOURCE_LATCH!r} or null"
    ),
    "t_ped_to_brake": (
        "the same drop rule referenced to the pedestrian's first moving frame instead of a latch: the pedestrian "
        "start to the first speed drop; not a latency"
    ),
    "min_centre_distance": "planar (x, z) distance between car/chassis and pedestrian/pelvis rows, t >= 0",
    "contact": "a 'begin' row of contacts.jsonl, not at_start, between actors car and pedestrian",
}


class MeasureError(ValueError):
    """A launch's evidence cannot be measured (the message says why)."""


class ContextError(ValueError):
    """An item does not say what this tool needs (v_cmd, crossing z)."""


# ----------------------------------------------------------------------------------------------- readers


@dataclass(frozen=True)
class Sample:
    frame: int
    t: float
    x: float
    z: float
    vx: float
    vz: float

    @property
    def speed(self) -> float:
        return math.hypot(self.vx, self.vz)


def read_actors(path: Path) -> tuple[list[Sample], list[Sample]]:
    """The car/chassis and pedestrian/pelvis samples of ``actors.csv``, each by time."""
    car: list[Sample] = []
    ped: list[Sample] = []
    try:
        handle = path.open(newline="", encoding="utf-8")
    except OSError as exc:
        raise MeasureError(f"cannot read {path}: {exc}") from exc
    with handle:
        reader = csv.DictReader(handle)
        missing = [c for c in ACTOR_COLUMNS if c not in (reader.fieldnames or ())]
        if missing:
            raise MeasureError(f"{path.name}: columns missing: {missing}")
        for number, row in enumerate(reader, start=2):
            key = (row["actor_id"], row["part_id"])
            target = (
                car
                if key == (CAR_ACTOR, CAR_PART)
                else ped
                if key == (PED_ACTOR, PED_PART)
                else None
            )
            if target is None:
                continue
            try:
                values = [float(row[c]) for c in ("t", "pose_x", "pose_z", "vx", "vz")]
                frame = int(row["frame"])
            except (TypeError, ValueError) as exc:
                raise MeasureError(f"{path.name}:{number}: {exc}") from exc
            if not all(math.isfinite(v) for v in values):
                raise MeasureError(f"{path.name}:{number}: a value is not finite")
            target.append(Sample(frame, *values))
    car.sort(key=lambda s: s.t)
    ped.sort(key=lambda s: s.t)
    return car, ped


def _jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MeasureError(f"cannot read {path}: {exc}") from exc
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = loads_strict(line)
        except ValueError as exc:
            raise MeasureError(f"{path.name} line {number}: {exc}") from exc
        if not isinstance(row, dict):
            raise MeasureError(f"{path.name} line {number}: not an object")
        rows.append(row)
    return rows


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def latch_time(path: Path) -> tuple[float | None, str | None]:
    """(t of the first ``stop_latched: true`` row of ``safety_events.jsonl``, a note when there is none)."""
    if not path.is_file():
        return None, "no safety_events.jsonl: no stop_latched time, so t_lat_s is null"
    rows = [r for r in _jsonl(path) if r.get("type") != "header"]
    if not any("stop_latched" in r for r in rows):
        return (
            None,
            "safety_events.jsonl has no stop_latched field: no stop_latched time, so t_lat_s is null",
        )
    for row in rows:
        if row.get("stop_latched") is True and (t := _number(row.get("t"))) is not None:
            return t, None
    return None, "stop_latched never became true in safety_events.jsonl, so t_lat_s is null"


def first_car_pedestrian_contact(path: Path) -> tuple[bool, float | None, float | None]:
    """(any car-pedestrian ``begin`` contact, the first one's t, its relative speed)."""
    found: list[tuple[float, float | None]] = []
    for row in _jsonl(path):
        if (
            row.get("type") != "contact"
            or row.get("event") != "begin"
            or row.get("at_start") is True
        ):
            continue
        if {row.get("actor_a"), row.get("actor_b")} != {CAR_ACTOR, PED_ACTOR}:
            continue
        t = _number(row.get("t"))
        if t is not None:
            found.append((t, _number(row.get("relative_speed"))))
    if not found:
        return False, None, None
    t, speed = min(found, key=lambda pair: pair[0])
    return True, t, speed


# ------------------------------------------------------------------------------------------ measurements


def crossing(series: Sequence[Sample], level: float, start: int) -> tuple[float, int] | None:
    """(t, index) of the first sample from ``start`` on whose speed is at or below ``level``; t is interpolated
    between that sample and its predecessor (the sample's own t when it is the first one searched)."""
    for i in range(start, len(series)):
        speed = series[i].speed
        if speed > level:
            continue
        if i == start:
            return series[i].t, i
        before = series[i - 1]
        fraction = (before.speed - level) / (before.speed - speed)
        return before.t + fraction * (series[i].t - before.t), i
    return None


def _a_max(
    car: Sequence[Sample], v_cmd: float, notes: list[str]
) -> tuple[float, float, float] | None:
    """(a_max, t at 0.9 v_cmd, t at 0.1 v_cmd) of the first braking after the car has reached 0.9 v_cmd."""
    high, low = A_HIGH * v_cmd, A_LOW * v_cmd
    cruise = next((i for i, s in enumerate(car) if s.speed > high), None)
    if cruise is None:
        notes.append(f"the car's speed never exceeded 0.9 v_cmd ({high:g} m/s)")
        return None
    hi = crossing(car, high, cruise)
    if hi is None:
        notes.append(
            f"the car's speed never fell back to 0.9 v_cmd ({high:g} m/s): it never braked"
        )
        return None
    lo = crossing(car, low, hi[1])
    if lo is None:
        notes.append(f"the car's speed never fell to 0.1 v_cmd ({low:g} m/s) before the run ended")
        return None
    if lo[0] <= hi[0]:
        notes.append("the 0.1 v_cmd crossing is not after the 0.9 v_cmd crossing")
        return None
    return (high - low) / (lo[0] - hi[0]), hi[0], lo[0]


def _first_index(series: Sequence[Sample], t: float) -> int | None:
    return next((i for i, s in enumerate(series) if s.t >= t), None)


def _first_drop(car: Sequence[Sample], t_ref: float) -> tuple[float, Sample | None] | None:
    """(the car's speed at the first frame from ``t_ref`` on, the first later frame whose speed is more than
    SPEED_DROP_M_S below it or None); None when the telemetry ends before ``t_ref``."""
    i0 = _first_index(car, t_ref)
    if i0 is None:
        return None
    v_ref = car[i0].speed
    return v_ref, next((s for s in car[i0:] if s.speed < v_ref - SPEED_DROP_M_S), None)


def _t_lat(
    car: Sequence[Sample], t_latch: float | None, t_ped: float | None, notes: list[str]
) -> dict[str, Any]:
    """``t_lat_s`` (latch to speed drop; null without a latch time) and ``t_ped_to_brake_s`` (pedestrian start to
    speed drop; whenever the pedestrian moved and the car braked)."""
    out: dict[str, Any] = {
        "t_lat_s": None,
        "t_lat_source": None,
        "t_latch_s": t_latch,
        "t_drop_s": None,
        "t_lat_v_ref_m_s": None,
        "t_ped_to_brake_s": None,
    }
    if t_ped is not None:
        found = _first_drop(car, t_ped)
        if found is None:
            notes.append("t_ped_to_brake_s: the telemetry ends before the pedestrian starts")
        elif found[1] is None:
            notes.append(
                f"t_ped_to_brake_s: the speed never dropped by more than {SPEED_DROP_M_S:g} m/s: "
                "the car never braked"
            )
        else:
            out["t_ped_to_brake_s"] = found[1].t - t_ped
    if t_latch is None:
        return out
    found = _first_drop(car, t_latch)
    if found is None:
        notes.append("t_lat_s: the telemetry ends before the stop_latched time")
        return out
    out["t_lat_v_ref_m_s"] = found[0]
    if found[1] is None:
        notes.append(
            f"t_lat_s: the speed never dropped by more than {SPEED_DROP_M_S:g} m/s after the latch"
        )
        return out
    out["t_drop_s"] = found[1].t
    out["t_lat_s"] = found[1].t - t_latch
    out["t_lat_source"] = SOURCE_LATCH
    return out


def _min_distance(car: Sequence[Sample], ped: Sequence[Sample]) -> tuple[float, float] | None:
    by_frame = {s.frame: s for s in ped}
    best: tuple[float, float] | None = None
    for c in car:
        p = by_frame.get(c.frame)
        if p is None:
            continue
        d = math.hypot(c.x - p.x, c.z - p.z)
        if best is None or d < best[0]:
            best = (d, c.t)
    return best


def _r(value: Any) -> Any:
    return round(value, 6) if isinstance(value, float) else value


def _measure(
    evidence: Path, v_cmd: float, path_z: float, out: dict[str, Any], notes: list[str]
) -> None:
    actors = evidence / "telemetry" / "actors.csv"
    if not actors.is_file():
        raise MeasureError(f"{actors} is missing")
    car_all, ped_all = read_actors(actors)
    if not car_all:
        raise MeasureError(f"{actors.name} has no {CAR_ACTOR}/{CAR_PART} rows")
    if not ped_all:
        raise MeasureError(f"{actors.name} has no {PED_ACTOR}/{PED_PART} rows")
    car = [s for s in car_all if s.t >= 0]
    ped = [s for s in ped_all if s.t >= 0]
    if not car or not ped:
        raise MeasureError(f"{actors.name} has no rows from release (t >= 0)")

    start = next((s for s in ped if s.speed > PED_MOVING_M_S), None)
    t_ped: float | None = None
    if start is None:
        notes.append(f"the pedestrian never moved (speed above {PED_MOVING_M_S:g} m/s)")
    else:
        car_then = next((s for s in car if s.frame == start.frame), None)
        if car_then is None:
            raise MeasureError(f"no car row at the pedestrian's first moving frame {start.frame}")
        t_ped = start.t
        distance = (path_z - CAPSULE_RADIUS_M) - (car_then.z + CAR_FRONT_M)
        out.update(
            ped_start_frame=start.frame,
            ped_start_t_s=start.t,
            car_z_at_ped_start_m=car_then.z,
            ttc0_distance_m=distance,
            ttc0_s=distance / v_cmd,
            ttc0_estimate_s=abs(ped[0].x) / PED_PACE_CODE_M_S
            + (TRIGGER_MARGIN_M - CAR_FRONT_M) / v_cmd,
        )

    brake = _a_max(car, v_cmd, notes)
    if brake is not None:
        out.update(a_max_m_s2=brake[0], a_max_t_hi_s=brake[1], a_max_t_lo_s=brake[2])

    t_latch, latch_note = latch_time(evidence / "safety_events.jsonl")
    if latch_note:
        notes.append(latch_note)
    out.update(_t_lat(car, t_latch, t_ped, notes))
    metrics = evidence / "metrics.json"
    if metrics.is_file():
        try:
            final = json.loads(metrics.read_text(encoding="utf-8")).get("stop_latched")
            out["stop_latched_final"] = final if isinstance(final, bool) else None
        except (OSError, ValueError, AttributeError):
            notes.append("metrics.json is unreadable: no stop_latched_final")

    nearest = _min_distance(car, ped)
    if nearest is not None:
        out.update(min_centre_distance_m=nearest[0], min_centre_distance_t_s=nearest[1])

    contacts = evidence / "contacts.jsonl"
    if contacts.is_file():
        hit, t, speed = first_car_pedestrian_contact(contacts)
        out.update(contact=hit, contact_first_t_s=t, contact_relative_speed_m_s=speed)
    else:
        notes.append("no contacts.jsonl: contact unknown")


# The per-launch measurements; null until measured.
MEASUREMENT_FIELDS = (
    "ped_start_frame",
    "ped_start_t_s",
    "car_z_at_ped_start_m",
    "ttc0_distance_m",
    "ttc0_s",
    "ttc0_estimate_s",
    "a_max_m_s2",
    "a_max_t_hi_s",
    "a_max_t_lo_s",
    "t_lat_s",
    "t_lat_source",
    "t_latch_s",
    "t_drop_s",
    "t_lat_v_ref_m_s",
    "t_ped_to_brake_s",
    "stop_latched_final",
    "min_centre_distance_m",
    "min_centre_distance_t_s",
    "contact",
    "contact_first_t_s",
    "contact_relative_speed_m_s",
)


def _blank(evidence: Path, v_cmd: float | None, path_z: float | None) -> dict[str, Any]:
    return {
        "evidence": str(evidence),
        "status": STATUS_NOT_MEASURED,
        "reason": None,
        "v_cmd_m_s": v_cmd,
        "path_z_m": path_z,
        **dict.fromkeys(MEASUREMENT_FIELDS),
        "notes": [],
    }


def measure_launch(evidence: Path, v_cmd: float, path_z: float) -> dict[str, Any]:
    """The measurements of one launch's evidence directory (see the module docstring)."""
    out = _blank(evidence, v_cmd, path_z)
    notes: list[str] = out["notes"]
    try:
        if not v_cmd > 0:
            raise MeasureError(f"v_cmd must be positive, not {v_cmd}")
        _measure(evidence, v_cmd, path_z, out, notes)
    except MeasureError as exc:
        out["reason"] = str(exc)
        return out
    out["status"] = STATUS_MEASURED
    return {key: _r(value) for key, value in out.items()}


# ------------------------------------------------------------------------------------------------ results


def _read_json(path: Path, what: str) -> Any:
    try:
        return loads_strict(path.read_bytes())
    except (OSError, ValueError) as exc:
        raise ContextError(f"cannot read {what} {path}: {exc}") from exc


def item_context(entry: Mapping[str, Any]) -> tuple[float, float]:
    """(v_cmd, crossing z) of a ``results.json`` item entry: its ``meta`` (``v_cmd``, ``crossing_z_m``), else its
    goal's ``/command/speed_m_s`` and its scene's ``protected_actor`` hazard path z."""
    meta = entry.get("meta") or {}
    v_cmd = _number(meta.get("v_cmd")) if isinstance(meta, Mapping) else None
    if v_cmd is None:
        try:
            goal = _read_json(Path(str(entry.get("goal_path"))), "goal")
        except ContextError as exc:
            raise ContextError(f"v_cmd is not in the item's meta and {exc}") from exc
        command = goal.get("command") if isinstance(goal, dict) else None
        v_cmd = _number(command.get("speed_m_s")) if isinstance(command, dict) else None
        if v_cmd is None:
            raise ContextError(
                "v_cmd is in neither the item's meta nor its goal /command/speed_m_s"
            )
    path_z = _number(meta.get("crossing_z_m")) if isinstance(meta, Mapping) else None
    if path_z is None:
        try:
            scene = _read_json(Path(str(entry.get("scene_path"))), "scene")
        except ContextError as exc:
            raise ContextError(f"the crossing z is not in the item's meta and {exc}") from exc
        zs = {
            point.get("z")
            for hazard in (scene.get("hazards") or [] if isinstance(scene, dict) else [])
            if isinstance(hazard, dict) and hazard.get("kind") == "protected_actor"
            for point in hazard.get("path") or []
            if isinstance(point, dict)
        }
        if len(zs) != 1 or (path_z := _number(next(iter(zs)))) is None:
            raise ContextError(
                f"crossing z is not in the item's meta and the scene's protected_actor path z is {sorted(zs, key=str)}"
            )
    return v_cmd, path_z


def _stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "mean": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean": _r(sum(values) / len(values)),
        "min": _r(min(values)),
        "max": _r(max(values)),
    }


def summarize(item_id: str, rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    measured = [r for r in rows if r["status"] == STATUS_MEASURED]

    def values(key: str) -> list[float]:
        return [r[key] for r in measured if r[key] is not None]

    sources: dict[str, int] = {}
    for r in measured:
        if r["t_lat_source"] is not None:
            sources[r["t_lat_source"]] = sources.get(r["t_lat_source"], 0) + 1
    return {
        "item_id": item_id,
        "v_cmd_m_s": rows[0]["v_cmd_m_s"] if rows else None,
        "path_z_m": rows[0]["path_z_m"] if rows else None,
        "launches": len(rows),
        "measured": len(measured),
        "ttc0_s": _stats(values("ttc0_s")),
        "a_max_m_s2": _stats(values("a_max_m_s2")),
        "t_lat_s": _stats(values("t_lat_s")),
        "t_ped_to_brake_s": _stats(values("t_ped_to_brake_s")),
        "t_lat_sources": dict(sorted(sources.items())),
        "contacts": sum(1 for r in measured if r["contact"] is True),
    }


def measure_results(
    results: Mapping[str, Any], base_dir: Path
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(one record per row of ``results``, one summary per item) -- both sorted by item, seed, launch."""
    entries = {
        str(e.get("item_id")): e for e in results.get("items") or [] if isinstance(e, Mapping)
    }
    contexts: dict[str, tuple[float, float] | str] = {}
    for item_id, entry in entries.items():
        try:
            contexts[item_id] = item_context(entry)
        except ContextError as exc:
            contexts[item_id] = str(exc)
    launches: list[dict[str, Any]] = []
    rows = results.get("rows")
    if not isinstance(rows, list):
        raise SystemExit("results.json has no 'rows' list")
    for row in rows:
        if not isinstance(row, Mapping) or not all(
            k in row for k in ("item_id", "seed", "launch", "evidence")
        ):
            raise SystemExit(f"malformed row in results.json: {str(row)[:200]}")
    for row in sorted(rows, key=lambda r: (str(r["item_id"]), r["seed"], r["launch"])):
        evidence = Path(str(row["evidence"]))
        if not evidence.is_absolute():
            evidence = base_dir / evidence
        context = contexts.get(str(row["item_id"]), f"no item entry for {row['item_id']}")
        if isinstance(context, str):
            record = _blank(evidence, None, None)
            record["reason"] = context
        elif row.get("errored") is not False:
            record = _blank(evidence, *context)
            record["reason"] = (
                "the launch ended without a verdict (errored): no evidence to measure"
            )
        elif not evidence.is_dir():
            record = _blank(evidence, *context)
            record["reason"] = f"evidence directory {evidence} does not exist"
        else:
            record = measure_launch(evidence, *context)
        launches.append(
            {"item_id": row["item_id"], "seed": row["seed"], "launch": row["launch"], **record}
        )
    by_item: dict[str, list[dict[str, Any]]] = {}
    for record in launches:
        by_item.setdefault(record["item_id"], []).append(record)
    return launches, [summarize(item_id, by_item[item_id]) for item_id in sorted(by_item)]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results", type=Path, required=True, help="a v4_run_scene.py results.json"
    )
    parser.add_argument(
        "--out", type=Path, default=None, help="also write the document here (new file)"
    )
    args = parser.parse_args(argv)
    if args.out is not None and args.out.exists():
        raise SystemExit(f"refusing to overwrite: --out {args.out} already exists")
    data = args.results.read_bytes()
    try:
        results = loads_strict(data)
    except ValueError as exc:
        raise SystemExit(f"cannot read {args.results}: {exc}") from exc
    if not isinstance(results, dict) or results.get("schema_version") != RESULTS_SCHEMA:
        raise SystemExit(f"{args.results} is not {RESULTS_SCHEMA}")
    launches, items = measure_results(results, args.results.resolve().parent)
    document = {
        "schema_version": SCHEMA_VERSION,
        "provenance": provenance(__file__),
        "results": {
            "path": str(args.results.resolve()),
            "sha256": hashlib.sha256(data).hexdigest(),
            "runtime_lock_sha256": results.get("runtime_lock_sha256"),
        },
        "definitions": DEFINITIONS,
        "launches": launches,
        "items": items,
    }
    text = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if args.out is not None:
        with args.out.open("x", encoding="utf-8") as handle:
            handle.write(text)
    sys.stdout.write(text)
    missed = sum(1 for r in launches if r["status"] != STATUS_MEASURED)
    print(f"{len(launches) - missed} of {len(launches)} launches measured", file=sys.stderr)
    return EXIT_NOT_MEASURED if missed else 0


if __name__ == "__main__":
    sys.exit(main())
