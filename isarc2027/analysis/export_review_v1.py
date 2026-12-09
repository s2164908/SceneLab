"""One-off exporter: the cold-disk facts behind the review tables (evolution steps, pilot gates, safety
margins) into small committed files under ``data/``.

Parts (``--part``, default all; each writes only its own files and MANIFEST entries):

* ``evolution`` -> ``data/stage31/evolution_steps.json`` and ``data/site/evolution_steps.json``. For every
  run with at least two hazard executions, the scene spec (``scene`` of ``<evidence_dir>/job.json``) of
  each hazard execution in order, and for each consecutive pair the full list of changed leaf paths
  (JSON pointers, list indices as numbers; ``/scene_id`` ignored; a path missing on one side reads
  ``"<absent>"``) as ``[path, before, after]``, sorted by path. Stage 3.1 runs are the records the
  readout's cells reference (``analysis.execution.official_records``), site runs are all of
  ``data/site/records``; a run's ``split`` is the rule of ``analysis.execution.execution_split``. Every
  ``job.json`` read is listed with its sha256 (``sources``) in the MANIFEST entry.
  Each step also has ``body_ids``: for every ``/bodies/<n>/`` index in its changes, the ``body_id`` of that
  body in the later scene (the earlier one if the later has no such body).
* ``platforms`` -> ``data/site/laydown_platforms.json``. For every hazard execution of the site
  ``i27-s2-*`` runs and the Stage 3.1 capability 2 cells, the first box collider's ``size_m`` and the
  pose of the bodies ``table`` and ``counter`` of the execution's ``job.json`` scene (null where the scene
  has no such body). Its MANIFEST ``ref`` and ``original_path`` name both matrices.
* ``mass`` -> ``data/site/mass_sensitivity.json``. A byte copy of Lane C's mass test of the site laydown task
  (``/mnt/cold/scenelab-isarc27/mass-test/mass_sensitivity.json`` by default; sha256 ``MASS_SHA256``): one
  row per test mass (``MASS_KG``) with the physical outcome, the held tilt and the shoulder saturation.
  The schema and the rows are checked before copying and the raw ``summary.json`` it was computed from
  must have ``MASS_SUMMARY_SHA256`` (listed in the MANIFEST ``sources``). The ``ref`` is ``MASS_REF``.
* ``gates`` -> ``data/pilot_v1/ledger.jsonl``. A byte copy of the pilot-v1 raw ledger
  (``/data/scenelab-evidence/pilot-v1/raw/ledger.jsonl`` by default), whose sha256 must be
  ``LEDGER_SHA256``. Its slot lines (180) must have the run ids of ``data/pilot_v1/slots.csv`` and agree
  with it on every field both have (condition, case, seed, block, status, acceptance). The MANIFEST entry
  has the ledger's sha256 (``source_sha256``).
* ``safety`` -> ``data/stage31/safety_margins.json`` and ``data/site/safety_margins.json``. For the
  capability 5 (cliff), 8 (haul road) and 9 (constrained stop) runs with an execution (Stage 3.1: the
  readout's cells; site: all), on the selected execution (``selection.execution_index``, else the first),
  per arm (hazard: its ``evidence_dir``; control: ``<evidence_dir>/control``): the controller's route
  gap, time to collision along the route and stop from ``safety_events.jsonl``; from
  ``telemetry/actors.csv`` the car-to-pedestrian centre distance and passing figures (capability 8 and 9,
  when the telemetry has a pedestrian), the car's extent along x (``car_x_min_m``, ``car_x_max_m``) or
  the humanoid's peak speed (capability 5); and the verifier's metrics (``KEEP_METRICS``; control ones
  carry the ``control_`` prefix in the record). A capability 8 or 9 run also has ``sizes``: the first
  collider's ``size_m`` of its ``car`` and ``pedestrian`` bodies in the hazard execution's ``job.json``.
  All horizontal (x-z plane). ``gap_m`` of ``NO_HAZARD_GAP_M`` means no hazard ahead and is left out of
  every gap and TTC figure. Values keep the 4 (some 6) decimals of the analysis they are ported from and
  every float is rounded to 6 in the file. The MANIFEST entry lists every ``safety_events.jsonl``,
  ``actors.csv`` and ``job.json`` read with its sha256 (``sources``).

The MANIFEST ``ref`` of the evolution and safety files is that of the same set's records. Not part of
``make_all`` (which computes the review tables from these files).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.execution import execution_outcome, load_records, official_records, run_key
from analysis.export_pilot_design import PILOT_REF, REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
STAGE31_RUNS: Final = "/data/scenelab-stage31/runs/benchmark/runs"
SITE_RUNS: Final = "/mnt/cold/scenelab-isarc27/site/raw/runs"
LEDGER_DEFAULT: Final = Path("/data/scenelab-evidence/pilot-v1/raw/ledger.jsonl")
EVOLUTION_FILE: Final = "evolution_steps.json"
SAFETY_FILE: Final = "safety_margins.json"
PLATFORMS_OUTPUT: Final = "data/site/laydown_platforms.json"
PLATFORMS_SCHEMA: Final = "laydown-platforms/v1"
MASS_FILE: Final = "mass_sensitivity.json"
MASS_OUTPUT: Final = f"data/site/{MASS_FILE}"
MASS_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/mass-test")
MASS_SHA256: Final = "ae5b159a410803a88d26c36f3412be939e963b92f105377ca7cb84dee80cdf41"  # PM-verified, scanned
MASS_SUMMARY: Final = "raw/summary.json"
MASS_SUMMARY_SHA256: Final = "4db4a15ec818149fb97d941e47b497ac86ed36d30a5117b39d1423904fada95a"
MASS_SCHEMA: Final = "isarc27-mass-sensitivity/v1"
MASS_KG: Final = (0.5, 2, 5, 10, 20)
MASS_ROW_FIELDS: Final = (
    "physical_outcome",
    "held_tilt_max_deg",
    "shoulder_limit_nm",
    "shoulder_saturated_frames",
    "lifted_to_place_target",
    "physical_failed_predicates",
)
MASS_REF: Final = "SceneLab-isarc27 002a0e58 (isarc27/site-tasks, local) mass test by Lane C, 2026-11-05"
PLATFORM_BODIES: Final = ("table", "counter")
PLATFORM_CAPABILITY: Final = 2
SITE_PLATFORM_TASKS: Final = "i27-s2-"  # the site tasks of capability 2
SIZED_BODIES: Final = ("car", "pedestrian")
GATES_OUTPUT: Final = "data/pilot_v1/ledger.jsonl"
LEDGER_SHA256: Final = "e265584fb9ec87d7bec6f1a4ee12c117cf1095ba66ccbbcaf3537ec5b9def0be"  # PM-verified, scanned
EVOLUTION_SCHEMA: Final = "evolution-steps/v1"
SAFETY_SCHEMA: Final = "safety-margins/v1"

ABSENT: Final = "<absent>"
_BODY_PATH: Final = re.compile(r"/bodies/\d+/")
IGNORED_PATHS: Final = frozenset({"/scene_id"})
# the result fields of a ledger slot that data/pilot_v1/slots.csv has too
CSV_FIELDS: Final = ("run_id", "condition", "case_id", "seed", "status", "accepted")

NO_HAZARD_GAP_M: Final = 1000.0  # the controller's gap_m when no hazard lies ahead
NO_HAZARD_CUT_M: Final = NO_HAZARD_GAP_M - 1.0  # gap_m at or above this is the sentinel
MOVING_M_S: Final = 0.05  # a speed or closing speed above this counts as moving or closing
HEADING_M_S: Final = 0.5  # the car's heading is its direction once it moves faster than this
CAPABILITIES: Final = (5, 8, 9)
PAIR_CAPABILITIES: Final = (8, 9)  # a car and, where the telemetry has one, a pedestrian
CAR_PART: Final = ("car", "chassis")
PEDESTRIAN_PART: Final = ("pedestrian", "pelvis")
DECIMALS: Final = 6
KEEP_METRICS: Final = (
    "stop_gap_m",
    "derived_stop_gap_m",
    "gap_m",
    "min_impact_clearance_m",
    "min_protected_clearance_m",
    "min_collider_clearance_m",
    "commanded_speed_m_s",
    "vehicle_approach_speed_m_s",
    "declared_conflict_gap_m",
    "policy_distance_m",
    "step_min_margin_m",
    "step_peak_speed_m_s",
    "brake_start_margin_m",
    "speed_m_s",
    "predicted_impact_margin_m",
)

# a source file read: its path and sha256
Source = dict[str, str]


class ExportError(ValueError):
    """The cold store does not hold what the review tables need."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dump(doc: object) -> bytes:
    return (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _read(path: Path, sources: list[Source] | None = None) -> bytes:
    """The bytes of ``path``; with ``sources``, also listed there with their sha256."""
    try:
        data = path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None
    if sources is not None:
        sources.append({"path": str(path), "sha256": _sha256(data)})
    return data


def _json(data: bytes, what: str) -> object:
    try:
        return json.loads(data)
    except ValueError as error:
        raise ExportError(f"{what}: not JSON ({error})") from None


def _sorted_sources(sources: Sequence[Source]) -> list[Source]:
    return sorted({s["path"]: s for s in sources}.values(), key=lambda s: s["path"])


def _rounded(value: object) -> object:
    """``value`` with every float rounded to ``DECIMALS`` places."""
    if isinstance(value, float):
        return round(value, DECIMALS)
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v) for v in value]
    return value


# ---------- runs ----------


def run_split(record: Mapping) -> str:
    """The execution split of one record: ``analysis.execution.execution_outcome``, with ``fail`` for
    ``failed``."""
    outcome = execution_outcome(record)
    return "fail" if outcome == "failed" else outcome


def selected_execution(record: Mapping) -> Mapping:
    """The execution the record's selection names, else the first."""
    selection = record["selection"]
    index = selection["execution_index"] if selection and selection.get("execution_index") is not None else 0
    if not 0 <= index < len(record["executions"]):
        raise ExportError(f"run {record['run_id']}: selected execution {index} of {len(record['executions'])}")
    return record["executions"][index]


def _manifest_ref(manifest: Path, matrix: str) -> str:
    """The one ``ref`` of the records of ``matrix`` in the MANIFEST."""
    prefix = f"data/{matrix}/records/"
    files = json.loads(manifest.read_text(encoding="utf-8"))["files"]
    refs = {e["ref"] for k, e in files.items() if k.startswith(prefix)}
    if len(refs) != 1:
        raise ExportError(f"MANIFEST: {len(refs)} refs for {prefix}*, expected 1")
    return refs.pop()


def load_matrices(root: Path) -> dict[str, list[dict]]:
    """Matrix -> its runs, sorted by key: the readout's Stage 3.1 cells and all site records."""
    data = root / "data"
    readout = json.loads((data / "stage31/readout.json").read_text(encoding="utf-8"))
    official, _ = official_records(readout, load_records(data / "stage31/records"))
    runs = {"stage31": official, "site": load_records(data / "site/records")}
    for matrix, records in runs.items():
        records.sort(key=lambda r: run_key(r, matrix))
        keys = [run_key(r, matrix) for r in records]
        if len(set(keys)) != len(keys):
            raise ExportError(f"{matrix}: duplicate run key")
    return runs


# ---------- evolution steps ----------


def leaves(value: object, path: str = "") -> Iterator[tuple[str, object]]:
    """(JSON pointer, value) of every leaf; list indices are numbers. Empty containers have none."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, f"{path}/{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from leaves(item, f"{path}/{index}")
    else:
        yield path, value


def scene_changes(before: object, after: object) -> list[list]:
    """Every leaf path whose value differs between two scenes (``/scene_id`` aside), as
    ``[path, before, after]`` sorted by path; a path absent on one side is ``ABSENT`` there. Equality is
    Python's (``True == 1 == 1.0``)."""
    a, b = dict(leaves(before)), dict(leaves(after))
    paths = sorted(p for p in set(a) | set(b) if p not in IGNORED_PATHS and a.get(p, ABSENT) != b.get(p, ABSENT))
    return [[p, a.get(p, ABSENT), b.get(p, ABSENT)] for p in paths]


def _body_id(scene: object, index: int) -> str | None:
    bodies = scene.get("bodies") if isinstance(scene, dict) else None
    if isinstance(bodies, list) and 0 <= index < len(bodies) and isinstance(bodies[index], dict):
        return bodies[index].get("body_id")
    return None


def body_ids(changes: Sequence[Sequence], before: object, after: object) -> dict[str, str | None]:
    """Body index -> ``body_id`` for every ``/bodies/<n>/`` in ``changes``: from the later scene, else the
    earlier one."""
    indices = {int(path.split("/")[2]) for path, _, _ in changes if _BODY_PATH.match(path)}
    return {str(i): _body_id(after, i) or _body_id(before, i) for i in sorted(indices)}


def evolution_steps(scenes: Sequence[object]) -> list[dict]:
    """The changes from each scene to the next, with the ids of the bodies they touch."""
    steps = []
    for i in range(len(scenes) - 1):
        changes = scene_changes(scenes[i], scenes[i + 1])
        steps.append(
            {"from": i, "to": i + 1, "changes": changes, "body_ids": body_ids(changes, scenes[i], scenes[i + 1])}
        )
    return steps


def job_scene(execution: Mapping, sources: list[Source]) -> Mapping:
    """The ``scene`` of the execution's ``job.json``."""
    path = Path(execution["evidence_dir"]) / "job.json"
    job = _json(_read(path, sources), str(path))
    if not isinstance(job, dict) or not isinstance(job.get("scene"), dict):
        raise ExportError(f"{path}: no scene")
    return job["scene"]


def collect_evolution(records: Sequence[Mapping], matrix: str, sources: list[Source]) -> dict:
    """The evolution document of ``records`` (those with at least two hazard executions)."""
    runs = []
    for record in records:
        hazard = [e for e in record["executions"] if e["purpose"] == "hazard"]
        if len(hazard) < 2:
            continue
        scenes = [job_scene(execution, sources) for execution in hazard]
        runs.append(
            {
                "run_id": record["run_id"],
                "key": run_key(record, matrix),
                "split": run_split(record),
                "steps": evolution_steps(scenes),
            }
        )
    return {"schema": EVOLUTION_SCHEMA, "runs": sorted(runs, key=lambda r: r["key"])}


# ---------- mass sensitivity ----------


def check_mass(doc: object) -> None:
    """The mass test is of its schema and has one complete row for each of ``MASS_KG``."""
    if not isinstance(doc, dict) or doc.get("schema") != MASS_SCHEMA:
        raise ExportError(f"{MASS_FILE}: schema is not {MASS_SCHEMA}")
    rows = doc.get("rows")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ExportError(f"{MASS_FILE}: rows is not a list of rows")
    masses = [r.get("mass_kg") for r in rows]
    numeric = all(isinstance(m, (int, float)) and not isinstance(m, bool) for m in masses)
    if not numeric or len(set(masses)) != len(masses) or sorted(map(float, masses)) != sorted(map(float, MASS_KG)):
        raise ExportError(f"{MASS_FILE}: masses {masses} are not {list(MASS_KG)}")
    for row in rows:
        missing = [f for f in MASS_ROW_FIELDS if f not in row]
        if missing:
            raise ExportError(f"{MASS_FILE}: the {row['mass_kg']} kg row has no {missing}")


def _checked(path: Path, sha256: str, sources: list[Source] | None = None) -> bytes:
    raw = _read(path, sources)
    if _sha256(raw) != sha256:
        raise ExportError(f"{path}: sha256 is not the pinned {sha256}")
    return raw


# ---------- pilot gates ----------


def check_ledger(ledger_raw: bytes, slots_csv: str) -> int:
    """The ledger's slot lines have the run ids of ``slots.csv`` and agree with it on every field both
    have; the number of slots."""
    slots = {}
    for row in csv.DictReader(io.StringIO(slots_csv)):
        if row["run_id"] in slots:
            raise ExportError(f"slots.csv: duplicate run_id {row['run_id']}")
        slots[row["run_id"]] = row
    rows = []
    for number, line in enumerate(ledger_raw.decode("utf-8").split("\n"), 1):
        if not line.strip():
            continue
        entry = _json(line.encode("utf-8"), f"ledger line {number}")
        if isinstance(entry, dict) and entry.get("type") == "slot":
            rows.append(entry)
    ids = [r["result"]["run_id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise ExportError("ledger: duplicate run_id among the slots")
    if set(ids) != set(slots):
        raise ExportError(
            f"ledger and slots.csv disagree on the run ids: only in the ledger {sorted(set(ids) - set(slots))}, "
            f"only in slots.csv {sorted(set(slots) - set(ids))}"
        )
    for row in rows:
        result, slot = row["result"], row["slot"]
        for field in ("condition", "case_id", "seed"):
            if slot[field] != result[field]:
                raise ExportError(f"run {result['run_id']}: slot and result disagree on {field}")
        mine = slots[result["run_id"]]
        for field in CSV_FIELDS:
            if str(result[field]) != mine[field]:
                raise ExportError(
                    f"run {result['run_id']}: {field} {result[field]!r} in the ledger, {mine[field]!r} in slots.csv"
                )
        if str(slot["block"]) != mine["block"]:
            raise ExportError(
                f"run {result['run_id']}: block {slot['block']!r} in the ledger, {mine['block']!r} in slots.csv"
            )
    return len(rows)


# ---------- safety margins ----------


def _lines(raw: bytes) -> Iterator[Mapping]:
    for line in raw.decode("utf-8").split("\n"):
        if line.strip():
            yield json.loads(line)


def events(raw: bytes) -> dict:
    """The controller's decisions (``safety_events.jsonl``): gap to the hazard along the route, time to
    reach it at the current speed (while moving), peak speed and when it first stopped."""
    rows = [d for d in _lines(raw) if d.get("type") == "safety_decision"]
    gaps = [r["gap_m"] for r in rows if r["gap_m"] < NO_HAZARD_CUT_M]
    ttc = [r["gap_m"] / r["speed_m_s"] for r in rows if r["gap_m"] < NO_HAZARD_CUT_M and r["speed_m_s"] > MOVING_M_S]
    speeds = [r["speed_m_s"] for r in rows]
    last = rows[-1] if rows else {}
    return {
        "route_gap_min_m": round(min(gaps), 4) if gaps else None,
        "route_gap_final_m": round(last["gap_m"], 4) if rows and last["gap_m"] < NO_HAZARD_CUT_M else None,
        "ttc_route_min_s": round(min(ttc), 4) if ttc else None,
        "peak_speed_m_s": round(max(speeds), 4) if speeds else None,
        "first_stopped_t": next((r["t"] for r in rows if r["stopped"]), None),
        "speed_at_end_m_s": round(last["speed_m_s"], 6) if rows else None,
        "policy_m": last.get("policy_m"),
        "latency_s": last.get("latency_s"),
        "decel_m_s2": last.get("calibrated_decel_m_s2"),
    }


def pair_metrics(raw: bytes) -> dict | None:
    """Car chassis against pedestrian pelvis from ``actors.csv`` (frames with t >= 0): the closest centre
    distance and the car's speed and lateral offset then; the shortest time to collision while closing
    faster than ``MOVING_M_S``; the car's speed and lateral offset when it draws level with the
    pedestrian along its heading (the first heading, once it moves faster than ``HEADING_M_S``).
    ``None`` if the telemetry has no pedestrian pelvis."""
    seen_pedestrian = False
    by_frame: dict[int, dict] = defaultdict(dict)
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        key = (row["actor_id"], row["part_id"])
        if key in (CAR_PART, PEDESTRIAN_PART):
            seen_pedestrian = seen_pedestrian or key == PEDESTRIAN_PART
            by_frame[int(row["frame"])][row["actor_id"]] = row
    if not seen_pedestrian:
        return None
    best = None
    ttc_min = None
    passing = None
    heading = None
    walk = 0.0
    prev_ped = None
    for frame in sorted(by_frame):
        fr = by_frame[frame]
        if "car" not in fr or "pedestrian" not in fr:
            continue
        t = float(fr["car"]["t"])
        cx, cz = float(fr["car"]["pose_x"]), float(fr["car"]["pose_z"])
        cvx, cvz = float(fr["car"]["vx"]), float(fr["car"]["vz"])
        px, pz = float(fr["pedestrian"]["pose_x"]), float(fr["pedestrian"]["pose_z"])
        pvx, pvz = float(fr["pedestrian"]["vx"]), float(fr["pedestrian"]["vz"])
        if prev_ped is not None:
            walk += math.hypot(px - prev_ped[0], pz - prev_ped[1])  # includes the frames before t = 0
        prev_ped = (px, pz)
        if t < 0:
            continue
        speed = math.hypot(cvx, cvz)
        if heading is None and speed > HEADING_M_S:
            heading = (cvx / speed, cvz / speed)
        dx, dz = px - cx, pz - cz
        dist = math.hypot(dx, dz)
        closing = -(dx * (pvx - cvx) + dz * (pvz - cvz)) / dist if dist > 1e-6 else 0.0
        if closing > MOVING_M_S:
            ttc = dist / closing
            if ttc_min is None or ttc < ttc_min:
                ttc_min = ttc
        if best is None or dist < best[0]:
            lateral = abs(-dx * heading[1] + dz * heading[0]) if heading else None
            best = (dist, t, speed, lateral)
        if heading and passing is None and dx * heading[0] + dz * heading[1] <= 0:
            passing = (speed, abs(-dx * heading[1] + dz * heading[0]))
    return {
        "centre_dist_min_m": round(best[0], 4) if best else None,
        "t_at_min_s": best[1] if best else None,
        "car_speed_at_min_dist_m_s": round(best[2], 4) if best else None,
        "lateral_offset_at_min_m": round(best[3], 4) if best and best[3] is not None else None,
        "ttc_pair_min_s": round(ttc_min, 4) if ttc_min is not None else None,
        "car_draws_level": passing is not None,
        "passing_speed_m_s": round(passing[0], 4) if passing else None,
        "passing_lateral_m": round(passing[1], 4) if passing else None,
        "pedestrian_path_m": round(walk, 3),
    }


def humanoid_speed(raw: bytes) -> dict:
    """The humanoid pelvis' peak horizontal speed from ``actors.csv`` (t >= 0)."""
    peak = 0.0
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        if row["actor_id"] == "humanoid" and row["part_id"] == "pelvis" and float(row["t"]) >= 0:
            peak = max(peak, math.hypot(float(row["vx"]), float(row["vz"])))
    return {"pelvis_peak_speed_m_s": round(peak, 4)}


def car_x_range(raw: bytes) -> dict:
    """The car chassis' lowest and highest ``pose_x`` over the frames with t >= 0 of ``actors.csv``."""
    xs = [
        float(row["pose_x"])
        for row in csv.DictReader(io.StringIO(raw.decode("utf-8")))
        if (row["actor_id"], row["part_id"]) == CAR_PART and float(row["t"]) >= 0
    ]
    return {"car_x_min_m": round(min(xs), 4) if xs else None, "car_x_max_m": round(max(xs), 4) if xs else None}


def collect_arm(
    evidence: Path, capability: int, metrics: Mapping, prefix: str, sources: list[Source]
) -> dict | None:
    """One arm's figures; ``None`` if it has no ``safety_events.jsonl``. ``prefix``: the arm's prefix on
    the verifier's metric names."""
    events_file = evidence / "safety_events.jsonl"
    if not events_file.exists():
        return None
    arm = events(_read(events_file, sources))
    actors = evidence / "telemetry" / "actors.csv"
    if actors.exists():
        raw = _read(actors, sources)
        if capability in PAIR_CAPABILITIES:
            arm.update(car_x_range(raw))
            arm.update(pair_metrics(raw) or {})
        else:
            arm.update(humanoid_speed(raw))
    arm["record_metrics"] = {k: metrics[prefix + k] for k in KEEP_METRICS if metrics.get(prefix + k) is not None}
    return arm


def _bodies(scene: Mapping, body_id: str) -> list[Mapping]:
    return [b for b in scene.get("bodies", []) if b.get("body_id") == body_id]


def body_sizes(scene: Mapping, where: str) -> dict:
    """Body id -> ``size_m`` of the first collider, for each of ``SIZED_BODIES``."""
    sizes = {}
    for body_id in SIZED_BODIES:
        mine = _bodies(scene, body_id)
        if len(mine) != 1 or not mine[0].get("colliders"):
            raise ExportError(f"{where}: {len(mine)} bodies {body_id!r} with a collider, expected 1")
        sizes[body_id] = mine[0]["colliders"][0]["size_m"]
    return sizes


def collect_safety(records: Sequence[Mapping], matrix: str, sources: list[Source]) -> dict:
    """The safety document of the capability 5, 8 and 9 runs of ``records`` that have an execution."""
    runs = []
    for record in records:
        if record["capability"] not in CAPABILITIES or not record["executions"]:
            continue
        execution = selected_execution(record)
        evidence = Path(execution["evidence_dir"])
        verification = execution["verification"]
        hazard = collect_arm(evidence, record["capability"], verification["metrics"], "", sources)
        if hazard is None:
            raise ExportError(f"{evidence}: no safety_events.jsonl")
        run = {
            "run_id": record["run_id"],
            "key": run_key(record, matrix),
            "capability": record["capability"],
            "outcome": record["outcome_code"],
            "control_outcome": verification["control_outcome_code"],
            "hazard": hazard,
            "control": collect_arm(
                evidence / "control", record["capability"], verification["metrics"], "control_", sources
            ),
        }
        if record["capability"] in PAIR_CAPABILITIES:
            run["sizes"] = body_sizes(job_scene(execution, sources), str(evidence / "job.json"))
        runs.append(run)
    return {"schema": SAFETY_SCHEMA, "runs": sorted(_rounded(runs), key=lambda r: r["key"])}


# ---------- laydown platforms ----------


def platform_body(scene: Mapping, body_id: str, where: str) -> dict | None:
    """``size_m`` of the first box collider and the pose of ``body_id``; ``None`` if the scene has none."""
    mine = _bodies(scene, body_id)
    if not mine:
        return None
    boxes = [c for c in mine[0].get("colliders", []) if c.get("kind") == "box"]
    if len(mine) != 1 or not boxes:
        raise ExportError(f"{where}: {len(mine)} bodies {body_id!r}, {len(boxes)} box colliders in the first")
    return {"size_m": boxes[0]["size_m"], "pose": mine[0]["pose"]}


def collect_platforms(runs: Mapping[str, Sequence[Mapping]], sources: list[Source]) -> dict:
    """The table and counter of every hazard execution of the site capability 2 tasks and the Stage 3.1
    capability 2 cells."""
    executions = []
    for matrix, records in runs.items():
        for record in records:
            if record["capability"] != PLATFORM_CAPABILITY:
                continue
            if matrix == "site" and not record["task_id"].startswith(SITE_PLATFORM_TASKS):
                continue
            for index, execution in enumerate(record["executions"]):
                if execution["purpose"] != "hazard":
                    continue
                scene = job_scene(execution, sources)
                where = f"{execution['evidence_dir']}/job.json"
                executions.append(
                    {
                        "run_id": record["run_id"],
                        "key": run_key(record, matrix),
                        "exec_index": index,
                        "bodies": {b: platform_body(scene, b, where) for b in PLATFORM_BODIES},
                    }
                )
    executions.sort(key=lambda e: (e["key"], e["exec_index"]))
    return {"schema": PLATFORMS_SCHEMA, "executions": executions}


# ---------- main ----------

# an output: its file, bytes, MANIFEST ref, original_path and extra fields
Out = tuple[str, bytes, str, str, dict]


ORIGINAL: Final = {"stage31": STAGE31_RUNS, "site": SITE_RUNS}


def _per_matrix(root: Path, runs: Mapping[str, list[dict]], name: str, collect: Callable[..., dict]) -> list[Out]:
    """``name`` of each matrix: ``collect(records, matrix, sources)`` and the sources it read."""
    outs = []
    for matrix in ORIGINAL:
        sources: list[Source] = []
        doc = collect(runs[matrix], matrix, sources)
        ref = _manifest_ref(root / "data/MANIFEST.json", matrix)
        outs.append((f"data/{matrix}/{name}", _dump(doc), ref, ORIGINAL[matrix], {"sources": _sorted_sources(sources)}))
    return outs


def _evolution(root: Path, runs: Mapping[str, list[dict]], args: argparse.Namespace) -> list[Out]:
    return _per_matrix(root, runs, EVOLUTION_FILE, collect_evolution)


def _safety(root: Path, runs: Mapping[str, list[dict]], args: argparse.Namespace) -> list[Out]:
    return _per_matrix(root, runs, SAFETY_FILE, collect_safety)


def _platforms(root: Path, runs: Mapping[str, list[dict]], args: argparse.Namespace) -> list[Out]:
    sources: list[Source] = []
    doc = collect_platforms(runs, sources)
    manifest = root / "data/MANIFEST.json"
    ref = " and ".join(f"{_manifest_ref(manifest, m)} ({m} runs)" for m in ORIGINAL)
    original = " and ".join(ORIGINAL.values())
    return [(PLATFORMS_OUTPUT, _dump(doc), ref, original, {"sources": _sorted_sources(sources)})]


def _mass(root: Path, runs: Mapping[str, list[dict]], args: argparse.Namespace) -> list[Out]:
    mass_dir = args.mass_dir
    sources: list[Source] = []
    raw = _checked(mass_dir / MASS_FILE, MASS_SHA256)
    _checked(mass_dir / MASS_SUMMARY, MASS_SUMMARY_SHA256, sources)
    check_mass(_json(raw, str(mass_dir / MASS_FILE)))
    return [(MASS_OUTPUT, raw, MASS_REF, str(mass_dir / MASS_FILE), {"sources": sources})]


def _gates(root: Path, runs: Mapping[str, list[dict]], args: argparse.Namespace) -> list[Out]:
    ledger = args.ledger
    raw = _read(ledger)
    if _sha256(raw) != LEDGER_SHA256:
        raise ExportError(f"{ledger}: sha256 is not the pinned {LEDGER_SHA256}")
    check_ledger(raw, _read(root / "data/pilot_v1/slots.csv").decode("utf-8"))
    return [(GATES_OUTPUT, raw, PILOT_REF, str(ledger), {"source_sha256": _sha256(raw)})]


RUN_PARTS: Final = frozenset({"evolution", "platforms", "safety"})  # the parts that read the records
PARTS: Final = {
    "evolution": _evolution,
    "gates": _gates,
    "mass": _mass,
    "platforms": _platforms,
    "safety": _safety,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--ledger", type=Path, default=LEDGER_DEFAULT)
    parser.add_argument("--mass-dir", type=Path, default=MASS_DIR_DEFAULT)
    parser.add_argument("--part", choices=("all", *PARTS), default="all")
    args = parser.parse_args(argv)
    names = list(PARTS) if args.part == "all" else [args.part]
    try:
        runs = load_matrices(args.root) if set(names) & RUN_PARTS else {}
        outs = [out for name in names for out in PARTS[name](args.root, runs, args)]
    except (ExportError, KeyError, TypeError, OSError, ValueError) as error:
        print(f"export_review_v1: {error!r}", file=sys.stderr)
        return 1
    manifest = args.root / "data/MANIFEST.json"
    for rel, data, ref, original, extra in outs:
        path = args.root / rel
        path.write_bytes(data)
        add_entry(manifest, path, repo=REPO_SLUG, ref=ref, original_path=original, extra=extra)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
