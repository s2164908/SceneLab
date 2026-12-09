"""One-off exporter (A6): the WP8 frozen-part runs and Lane C's offline measurements into
``data/v4/wp8_frozen/``.

WP8-sweep-v1 section 3.3 / 3.5 on the frozen runtime (``isarc27/v4-frozen`` 1884a777): the brake calibration
(4 speeds x 3 seeds = ``BRAKECAL_ROWS`` launches) and the speed sweep (8 speeds x 5 seeds = ``SPEED_ROWS``
launches), run by Lane C into ``/mnt/cold/scenelab-isarc27/v4/wp8-sweep`` (``--wp8-dir``) and measured offline by
Lane C's ``scripts/v4_wp8_measure.py`` (``--tool``, never imported or run here) into
``/mnt/cold/scenelab-isarc27/lane-a/wp8-measure`` (``--measure-dir``).

Byte copies (sha256 pinned below) into ``data/v4/wp8_frozen/``: ``brakecal.results.json`` and
``speed.results.json`` (the runner's ``results.json``), ``brakecal.measure.json`` and ``speed.measure.json`` (the
tool's output) and ``run_info.json``.  One file is made here, not copied: ``run_evidence.json``, one row per
launch with what ``analysis/wp8.py`` needs from the evidence directory and cannot get from the measure files, each
row naming the sha256 of the files it was read from: ``latency_s`` and the commanded speed of ``metrics.json``
(WP8-sweep-DEVIATIONS N5: t_lat is the controller's configured 0.05 s, read and checked from every run) and, of
``telemetry/actors.csv``, the pedestrian's pace (N2: the conflict window uses the measured v_walk) and the start
geometry the window depends on (the pedestrian's start x and z, the car's x when the pedestrian starts and at
release; N2's constants assume x = -4.0 and the car at x = 0).  The two results files carry ``verify_v3`` fields
(``passed``, ``failed_predicates``, ``error``, ``outcome``, ``safety_violation``): they are copied with the file,
recorded, and not used (PM R140); the MANIFEST entries of the results files say so.

Four more files are checked and their sha256 recorded in the MANIFEST entries: ``EXECUTION-NOTE-C.md``, the
measure tool, ``WP8-sweep-v1.md`` (frozen registration) and ``WP8-sweep-DEVIATIONS.md`` (append-only; pinned by prefix
through N8: the file must start with its first ``DEVIATIONS_BYTES`` bytes, sha256 ``DEVIATIONS_SHA256``, so a later
append breaks nothing; the whole file's sha256 at export time is recorded as ``deviations_sha256_at_export``.  A6 first
exported at N1-N6, 85581767...; N7 and N8, PM R216 / R221, are reading notes that change none of these files).

Checks before anything is written: the pinned shas; the row counts and the (item, seed, launch) sets; no launch
errored (a launch without a verdict would be "no verdict"); every measure row matches its results row (same item,
seed, launch, evidence directory, v_cmd) and is ``measured``; the measure files were made from these results files
by the tool at its pinned HEAD; ``t_lat_s`` is null in every measure row (N5); ``metrics.json`` of every launch has
``latency_s`` = 0.05 (within ``LATENCY_TOL_S``) and the launch's commanded speed.  Any failure prints a message and
exits 1 without writing.

The measure files are made outside ``make_all``; the commands are recorded in the MANIFEST entries.  This exporter
is not part of ``make_all`` either.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
WP8_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp8-sweep")
MEASURE_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/lane-a/wp8-measure")
REGISTRATION_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
TOOL_DEFAULT: Final = Path("/mnt/fast/scenelab-isarc27/lane-c/work/wp8-run/scripts/v4_wp8_measure.py")
OUTPUT_DIR: Final = "data/v4/wp8_frozen"
EVIDENCE_FILE: Final = "run_evidence.json"

BRAKECAL_RESULTS_SHA256: Final = "3b72ccb22d70193110a2f8abd521f884c4215a16b6557b5e45c1dacdcbe96f4a"
SPEED_RESULTS_SHA256: Final = "2cdb1f5f45e9217f326978627ad7de90b9ff28f5e92701c574c4cee8a5a6fac9"
RUN_INFO_SHA256: Final = "2a6c101afd024a237027b315732685703e030dbdf5f2085aad107af245bbe30d"
NOTE_SHA256: Final = "210c9bdaa50f8009d84a259447af969f9b98d4dab146da45d0cfef4b1996c11d"
BRAKECAL_MEASURE_SHA256: Final = "f293b4518ca6655b6b16392a061f6ce3c8aa272cc3688e8d25c90d7cb6ff4e2d"
SPEED_MEASURE_SHA256: Final = "c9f5d412d6467cdab194699050425934cd5bb9f6596773e31547d3cddf8ba381"
TOOL_SHA256: Final = "7b734dfd67af35f328ef9e026c45a44b490359d9d437dde0515a50c38507b9f3"
REGISTRATION_SHA256: Final = "ef1e98f1275742ac2588e72e55d814f7049f846f8c12d0eeb924e263acf2de42"
# WP8-sweep-DEVIATIONS.md is append-only: pinned by prefix through N8 (its first DEVIATIONS_BYTES bytes; the
# WP3-analysis-DEVIATIONS practice), the whole file's sha256 recorded at export time; A6 exported at N1-N6 (85581767...)
DEVIATIONS_SHA256: Final = "6e0676e5616c6c845349e48a8003c1ff624e31a8318191bb790b7acd9f90f1fc"
DEVIATIONS_BYTES: Final = 21394
DEVIATIONS_THROUGH: Final = "N8"
TOOL_HEAD: Final = "1884a7770809da53c8542df91be1220b6b7ead87"
RUNTIME_LOCK_SHA256: Final = "a69a42c47b9e5c5e3e3293cf9d4a362c4ec8a99d47b42df2e092bb07e48e553d"

RESULTS_SCHEMA: Final = "isarc27-v4-run-results/v1"
MEASURE_SCHEMA: Final = "isarc27-v4-wp8-measure/v1"
EVIDENCE_SCHEMA: Final = "isarc27-wp8-frozen-run-evidence/v1"
BRAKECAL_ROWS: Final = 12
SPEED_ROWS: Final = 40
T_LAT_S: Final = 0.05  # the controller's configured latency (N5), read from every metrics.json
LATENCY_TOL_S: Final = 1e-6  # metrics.json stores it as a float32: 0.05000000074505806
SPEED_TOL_M_S: Final = 1e-6
PED_MOVING_M_S: Final = 0.05  # the measure tool's threshold for "the pedestrian moves"
PED_ACTOR: Final = ("pedestrian", "pelvis")
CAR_ACTOR: Final = ("car", "chassis")

# set name -> (results subdirectory of --wp8-dir, item id prefix, v_cmd values, seeds)
SETS: Final = {
    "brakecal": ("brake-cal", "wp8-brakecal-v", (3, 5, 7, 10), (11, 22, 33)),
    "speed": ("speed", "wp8-sweep-v", (3, 4, 5, 6, 7, 8, 9, 10), (11, 22, 33, 44, 55)),
}
EXPECTED_ROWS: Final = {"brakecal": BRAKECAL_ROWS, "speed": SPEED_ROWS}

COMMAND_TEMPLATE: Final = (
    "cd /mnt/fast/scenelab-isarc27/lane-c/work/wp8-run && systemd-run --user --collect --wait --pipe "
    "-p MemoryMax=1500M -p MemorySwapMax=0 --setenv=TMPDIR=/mnt/fast/scenelab-isarc27/lane-a/tmp "
    "--setenv=PYTHONDONTWRITEBYTECODE=1 --setenv=GIT_OPTIONAL_LOCKS=0 "
    "--working-directory=/mnt/fast/scenelab-isarc27/lane-c/work/wp8-run "
    ".venv/bin/python scripts/v4_wp8_measure.py --results {results} --out {out}"
)
RUN_REF: Final = "Lane C WP8 frozen-part sweep (WP8-sweep-v1 section 3.3 / 3.5), run on isarc27/v4-frozen 1884a777"
MEASURE_REF: Final = (
    "scripts/v4_wp8_measure.py (isarc27/v4-frozen 1884a777) run by Lane A (A6) on the pinned results.json"
)
VERIFY_V3_NOTE: Final = (
    "the results.json rows carry verify_v3 fields (passed, failed_predicates, error, outcome, safety_violation): "
    "recorded in this copy, not used (PM R140)"
)
EVIDENCE_REF: Final = "made by analysis/export_wp8_frozen.py from the metrics.json and telemetry/actors.csv of the launches"


class ExportError(ValueError):
    """The cold store does not hold the pinned WP8 files, or they are inconsistent."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _checked_prefix(path: Path, sha256: str, n_bytes: int) -> str:
    """An append-only file must start with the pinned prefix; returns the whole file's sha256 (at export time)."""
    try:
        data = path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None
    if len(data) < n_bytes or _sha256(data[:n_bytes]) != sha256:
        raise ExportError(f"{path}: does not start with the pinned prefix ({n_bytes} bytes, sha256 {sha256})")
    return _sha256(data)


def _checked(path: Path, sha256: str) -> bytes:
    """The bytes of ``path``, which must have the pinned ``sha256``."""
    try:
        data = path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None
    if _sha256(data) != sha256:
        raise ExportError(f"{path}: sha256 is not the pinned {sha256}")
    return data


def _json(data: bytes, what: str) -> dict:
    try:
        doc = json.loads(data)
    except ValueError as error:
        raise ExportError(f"{what}: not JSON ({error})") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{what}: not an object")
    return doc


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _item_id(name: str, v_cmd: int) -> str:
    return f"{SETS[name][1]}{v_cmd:02d}"


def expected_keys(name: str) -> set[tuple[str, int, int]]:
    """(item id, seed, launch) of every launch of a set."""
    _, _, speeds, seeds = SETS[name]
    return {(_item_id(name, v), s, 1) for v in speeds for s in seeds}


def check_results(name: str, doc: Mapping[str, Any]) -> list[dict]:
    """The rows of a ``results.json``: the runner's schema and runtime lock, exactly the planned launches, each
    ``errored`` false, and every item's ``meta.v_cmd`` the speed its id names."""
    label = f"{name}.results.json"
    if doc.get("schema_version") != RESULTS_SCHEMA:
        raise ExportError(f"{label}: schema_version is not {RESULTS_SCHEMA}")
    if doc.get("runtime_lock_sha256") != RUNTIME_LOCK_SHA256:
        raise ExportError(f"{label}: runtime_lock_sha256 is not the pinned {RUNTIME_LOCK_SHA256}")
    rows = doc.get("rows")
    if not isinstance(rows, list) or len(rows) != EXPECTED_ROWS[name]:
        raise ExportError(f"{label}: {len(rows) if isinstance(rows, list) else rows!r} rows, not {EXPECTED_ROWS[name]}")
    keys = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not all(k in row for k in ("item_id", "seed", "launch", "errored", "evidence")):
            raise ExportError(f"{label}: row {i} lacks item_id / seed / launch / errored / evidence")
        if row["errored"] is not False:
            raise ExportError(f"{label}: row {i} ({row['item_id']} seed {row['seed']}) errored: no verdict")
        keys.append((row["item_id"], row["seed"], row["launch"]))
    if len(set(keys)) != len(keys) or set(keys) != expected_keys(name):
        raise ExportError(f"{label}: the (item, seed, launch) set is not the planned one")
    items = doc.get("items")
    if not isinstance(items, list):
        raise ExportError(f"{label}: no items list")
    speeds = {}
    for item in items:
        meta = item.get("meta") if isinstance(item, dict) else None
        speeds[item.get("item_id") if isinstance(item, dict) else None] = _num(meta.get("v_cmd")) if isinstance(meta, dict) else None
    for v_cmd in SETS[name][2]:
        if speeds.get(_item_id(name, v_cmd)) != float(v_cmd):
            raise ExportError(f"{label}: item {_item_id(name, v_cmd)} has meta.v_cmd {speeds.get(_item_id(name, v_cmd))!r}, not {v_cmd}")
    if set(speeds) != {_item_id(name, v) for v in SETS[name][2]}:
        raise ExportError(f"{label}: the items are not the planned ones")
    return rows


def check_measure(name: str, doc: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], results_sha256: str) -> None:
    """Lane C's measure document is of these results, made by the tool at its pinned HEAD, and has one measured
    row for each results row (same item, seed, launch, evidence directory and v_cmd); ``t_lat_s`` is null (N5)."""
    label = f"{name}.measure.json"
    if doc.get("schema_version") != MEASURE_SCHEMA:
        raise ExportError(f"{label}: schema_version is not {MEASURE_SCHEMA}")
    made_from = doc.get("results") or {}
    if made_from.get("sha256") != results_sha256:
        raise ExportError(f"{label}: made from results with sha256 {made_from.get('sha256')}, not {results_sha256}")
    provenance = doc.get("provenance") or {}
    if provenance.get("git_head") != TOOL_HEAD or provenance.get("dirty") is not False:
        raise ExportError(f"{label}: made at git_head {provenance.get('git_head')} (dirty {provenance.get('dirty')}), not clean {TOOL_HEAD}")
    launches = doc.get("launches")
    if not isinstance(launches, list) or len(launches) != len(rows):
        raise ExportError(f"{label}: {len(launches) if isinstance(launches, list) else launches!r} launches, not {len(rows)}")
    by_key = {(r["item_id"], r["seed"], r["launch"]): r for r in rows}
    seen = set()
    for launch in launches:
        key = (launch.get("item_id"), launch.get("seed"), launch.get("launch"))
        row = by_key.get(key)
        if row is None or key in seen:
            raise ExportError(f"{label}: launch {key} is not a (once-listed) row of the results")
        seen.add(key)
        if launch.get("status") != "measured":
            raise ExportError(f"{label}: launch {key} is {launch.get('status')!r} ({launch.get('reason')}): not measured")
        if launch.get("evidence") != row["evidence"]:
            raise ExportError(f"{label}: launch {key} evidence differs from the results row")
        v_cmd = int(key[0][len(SETS[name][1]):])
        if launch.get("v_cmd_m_s") != float(v_cmd):
            raise ExportError(f"{label}: launch {key} has v_cmd_m_s {launch.get('v_cmd_m_s')!r}, not {v_cmd}")
        if launch.get("t_lat_s") is not None:
            raise ExportError(f"{label}: launch {key} has t_lat_s {launch['t_lat_s']!r}; N5 says the frozen runtime gives none")
        for field in ("ttc0_s", "ttc0_estimate_s", "a_max_m_s2", "min_centre_distance_m"):
            if _num(launch.get(field)) is None:
                raise ExportError(f"{label}: launch {key} has no {field}")
        if not isinstance(launch.get("contact"), bool):
            raise ExportError(f"{label}: launch {key} has contact {launch.get('contact')!r}")
        if launch["contact"] and _num(launch.get("contact_relative_speed_m_s")) is None:
            raise ExportError(f"{label}: launch {key} has a contact without a relative speed")


def pedestrian_telemetry(actors: Path) -> dict[str, Any]:
    """From ``telemetry/actors.csv``, rows from release (t >= 0): the pedestrian's pace (``v_walk_m_s``: the mean planar
    speed of the ``pedestrian/pelvis`` rows above ``PED_MOVING_M_S``, with min, max and count) and the start geometry:
    the pedestrian's x and z at its last standing row before the first moving one, and the car's x at the first
    moving frame (``car_x_at_ped_start_m``) and at its first row from release (``car_x_release_m``)."""
    ped: list[tuple[int, float, float, float, float]] = []  # frame, t, x, z, speed
    car: dict[int, float] = {}
    car_first: tuple[float, float] | None = None  # t, x of the first row from release
    with actors.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            t = float(row["t"])
            if t < 0:
                continue
            key = (row["actor_id"], row["part_id"])
            if key == PED_ACTOR:
                speed = math.hypot(float(row["vx"]), float(row["vz"]))
                ped.append((int(row["frame"]), t, float(row["pose_x"]), float(row["pose_z"]), speed))
            elif key == CAR_ACTOR:
                car[int(row["frame"])] = float(row["pose_x"])
                if car_first is None or t < car_first[0]:
                    car_first = (t, float(row["pose_x"]))
    ped.sort(key=lambda r: r[1])
    moving = [i for i, r in enumerate(ped) if r[4] > PED_MOVING_M_S]
    if not moving:
        raise ExportError(f"{actors}: the pedestrian never moves")
    first = ped[moving[0]]
    start = ped[moving[0] - 1] if moving[0] > 0 else first
    if first[0] not in car or car_first is None:
        raise ExportError(f"{actors}: no car/chassis row at the pedestrian's first moving frame {first[0]}")
    speeds = [ped[i][4] for i in moving]
    return {
        "v_walk_m_s": round(statistics.fmean(speeds), 6),
        "v_walk_min_m_s": round(min(speeds), 6),
        "v_walk_max_m_s": round(max(speeds), 6),
        "moving_frames": len(speeds),
        "ped_start_x_m": round(start[2], 6),
        "ped_start_z_m": round(start[3], 6),
        "car_x_at_ped_start_m": round(car[first[0]], 6),
        "car_x_release_m": round(car_first[1], 6),
    }


def evidence_row(name: str, wp8_dir: Path, row: Mapping[str, Any]) -> dict[str, Any]:
    """The ``run_evidence.json`` row of one launch (refuses a latency other than ``T_LAT_S``)."""
    raw, prefix, _, _ = SETS[name]
    key = (row["item_id"], row["seed"], row["launch"])
    directory = wp8_dir / raw / "raw" / row["item_id"] / f"s{row['seed']}-l{row['launch']}"
    if not str(row["evidence"]).endswith(f"/{raw}/raw/{row['item_id']}/s{row['seed']}-l{row['launch']}"):
        raise ExportError(f"{name}: launch {key} evidence {row['evidence']} is not under {raw}/raw/<item>/s<seed>-l<launch>")
    metrics_path, actors_path = directory / "metrics.json", directory / "telemetry" / "actors.csv"
    try:
        metrics_bytes, actors_bytes = metrics_path.read_bytes(), actors_path.read_bytes()
    except OSError as error:
        raise ExportError(f"{name}: launch {key}: cannot read {error.filename}") from None
    metrics = _json(metrics_bytes, str(metrics_path))
    latency, speed = _num(metrics.get("latency_s")), _num(metrics.get("commanded_speed_m_s"))
    if latency is None or abs(latency - T_LAT_S) > LATENCY_TOL_S:
        raise ExportError(f"{name}: launch {key}: metrics.json latency_s is {metrics.get('latency_s')!r}, not {T_LAT_S}")
    v_cmd = int(row["item_id"][len(prefix):])
    if speed is None or abs(speed - v_cmd) > SPEED_TOL_M_S:
        raise ExportError(f"{name}: launch {key}: metrics.json commanded_speed_m_s is {metrics.get('commanded_speed_m_s')!r}, not {v_cmd}")
    return {
        "set": name,
        "item_id": row["item_id"],
        "seed": row["seed"],
        "launch": row["launch"],
        "evidence": row["evidence"],
        "metrics_sha256": _sha256(metrics_bytes),
        "latency_s": latency,
        "commanded_speed_m_s": speed,
        "calibrated_decel_m_s2": _num(metrics.get("calibrated_decel_m_s2")),
        "actors_sha256": _sha256(actors_bytes),
        **pedestrian_telemetry(actors_path),
    }


def evidence_document(rows: Sequence[Mapping[str, Any]]) -> str:
    doc = {
        "schema": EVIDENCE_SCHEMA,
        "definitions": {
            "latency_s": "metrics.json latency_s of the launch: the controller's configured actuation latency; N5 "
            f"takes it as t_lat of TTC_phys; every launch must have {T_LAT_S} (within {LATENCY_TOL_S})",
            "commanded_speed_m_s": "metrics.json commanded_speed_m_s; equals the launch's v_cmd",
            "calibrated_decel_m_s2": "metrics.json calibrated_decel_m_s2: the controller's configured deceleration "
            "(information only; a_max is measured by the brake calibration)",
            "v_walk_m_s": "mean planar speed (vx, vz) of the pedestrian/pelvis rows of telemetry/actors.csv from "
            f"release (t >= 0) while above {PED_MOVING_M_S} m/s; N2 takes the measured walking pace for the window",
            "ped_start_x_m": "pedestrian/pelvis x (planar, scene metres) at the last row before its first moving row "
            "(its standing start); N2's window constants assume -4.0",
            "ped_start_z_m": "pedestrian/pelvis z at the same row; the measure tool's TTC_0 uses the declared crossing z "
            "(path_z_m of the measure file) instead",
            "car_x_at_ped_start_m": "car/chassis x at the pedestrian's first moving frame; N2's constants assume 0",
            "car_x_release_m": "car/chassis x at its first row from release (t >= 0)",
        },
        "runs": sorted(rows, key=lambda r: (r["set"], r["item_id"], r["seed"], r["launch"])),
    }
    return json.dumps(doc, indent=1, sort_keys=True, allow_nan=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--wp8-dir", type=Path, default=WP8_DIR_DEFAULT)
    parser.add_argument("--measure-dir", type=Path, default=MEASURE_DIR_DEFAULT)
    parser.add_argument("--registration-dir", type=Path, default=REGISTRATION_DIR_DEFAULT)
    parser.add_argument("--tool", type=Path, default=TOOL_DEFAULT)
    args = parser.parse_args(argv)
    sources = {
        "brakecal.results.json": (args.wp8_dir / "brake-cal/raw/results.json", BRAKECAL_RESULTS_SHA256),
        "speed.results.json": (args.wp8_dir / "speed/raw/results.json", SPEED_RESULTS_SHA256),
        "brakecal.measure.json": (args.measure_dir / "brakecal.measure.json", BRAKECAL_MEASURE_SHA256),
        "speed.measure.json": (args.measure_dir / "speed.measure.json", SPEED_MEASURE_SHA256),
        "run_info.json": (args.wp8_dir / "run_info.json", RUN_INFO_SHA256),
    }
    try:
        data = {name: _checked(path, sha) for name, (path, sha) in sources.items()}
        _checked(args.wp8_dir / "EXECUTION-NOTE-C.md", NOTE_SHA256)
        _checked(args.tool, TOOL_SHA256)
        _checked(args.registration_dir / "WP8-sweep-v1.md", REGISTRATION_SHA256)
        deviations = _checked_prefix(args.registration_dir / "WP8-sweep-DEVIATIONS.md", DEVIATIONS_SHA256,
                                     DEVIATIONS_BYTES)
        run_info = _json(data["run_info.json"], "run_info.json")
        if run_info.get("head") != TOOL_HEAD or run_info.get("launches") != {"brakecal": BRAKECAL_ROWS, "sweep": SPEED_ROWS}:
            raise ExportError("run_info.json: head or launch counts differ from the pinned ones")
        evidence = []
        for name in SETS:
            results = _json(data[f"{name}.results.json"], f"{name}.results.json")
            rows = check_results(name, results)
            check_measure(name, _json(data[f"{name}.measure.json"], f"{name}.measure.json"), rows, sources[f"{name}.results.json"][1])
            evidence += [evidence_row(name, args.wp8_dir, row) for row in rows]
        evidence_text = evidence_document(evidence)
    except (ExportError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"export_wp8_frozen: {error!r}", file=sys.stderr)
        return 1
    extra = {
        "note_sha256": NOTE_SHA256,
        "tool_sha256": TOOL_SHA256,
        "tool_head": TOOL_HEAD,
        "registration_sha256": REGISTRATION_SHA256,
        "deviations_sha256": DEVIATIONS_SHA256,
        "deviations_bytes": DEVIATIONS_BYTES,
        "deviations_pin": "prefix (append-only file)",
        "deviations_through": DEVIATIONS_THROUGH,
        "deviations_sha256_at_export": deviations,
        "run_info_sha256": RUN_INFO_SHA256,
    }
    manifest = args.root / "data/MANIFEST.json"
    out = args.root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    for name, (path, _) in sources.items():
        (out / name).write_bytes(data[name])
        if name.endswith(".measure.json"):
            results_name = name.replace(".measure.", ".results.")
            command = COMMAND_TEMPLATE.format(results=sources[results_name][0], out=path)
            entry = {**extra, "command": command, "results_sha256": sources[results_name][1]}
            ref = MEASURE_REF
        elif name.endswith(".results.json"):
            entry, ref = {**extra, "note": VERIFY_V3_NOTE}, RUN_REF
        else:
            entry, ref = extra, RUN_REF
        add_entry(manifest, out / name, repo=REPO_SLUG, ref=ref, original_path=str(path), extra=entry)
    (out / EVIDENCE_FILE).write_text(evidence_text, encoding="utf-8", newline="\n")
    add_entry(
        manifest,
        out / EVIDENCE_FILE,
        repo=REPO_SLUG,
        ref=EVIDENCE_REF,
        original_path=f"{args.wp8_dir}/{{brake-cal,speed}}/raw/<item>/s<seed>-l<launch>/{{metrics.json,telemetry/actors.csv}}",
        extra=extra,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
