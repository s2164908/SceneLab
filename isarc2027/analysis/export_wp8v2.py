"""One-off exporter (A17): WP8-sweep-v2 (the v4 sweep "speed x appearance time", ray-only controller) from Lane C's
export into ``data/v4/wp8v2/rays_only/`` (sweep and gate runs) and ``data/v4/wp8v2/declared_path/`` (the brake
calibration).

Registration: ``WP8-sweep-v2.md`` (frozen, sha256 ``REGISTRATION_SHA256``) section 4.8: C's result file (one row per
run, with evidence directories and sha256) is imported by a one-off exporter with its sha256 pinned and its provenance
in the MANIFEST; ``declared_path`` and ``rays_only`` data in separate directories.  ``WP8-sweep-v2-DEVIATIONS.md``
(append-only) is pinned by prefix, through D9 (the WP3-analysis-DEVIATIONS practice): the file must start with its
first ``DEVIATIONS_BYTES`` bytes, sha256 ``DEVIATIONS_SHA256`` (D1-D9; D7, PM R201, is how section 4.4's "contact
without a ray hit" is read; D8, PM R216 / R221, the hazard arm; D9, PM R220 / R223, the TTC*_safe lower end coarse-only
and R217's reading a post-hoc sensitivity), so a later append (D10, ...) breaks nothing; the whole
file's sha256 at export time is recorded (``deviations_sha256_at_export``).

Read from ``--wp8v2-dir`` (``/mnt/cold/scenelab-isarc27/v4/wp8-v2``), each file's sha256 pinned below and checked:

* ``export/wp8v2-runs.json`` (C's exporter, tool HEAD ``TOOL_HEAD``; 182 runs, ~77 MB, with every run's telemetry rows
  and event stream) and ``export/evidence-manifest.json`` (per run the evidence directory and the sha256 of its
  files, made from the same export);
* ``grid/items/grid.json``, ``densify/densify-plan.json``, ``brake-cal/calibration.json``: the files the export header
  names (their sha256 in the header must be the pinned ones);
* the runner's four ``raw/results.json`` (gate, grid, densify, brake-cal; their sha256 are in the export header's
  ``sources``): only ``attempts``, ``infra_retries`` and ``errored`` are taken, per run (the C cross-check of the
  runner-internal infra retry; section 1.3 does not count it);
* every run's ``job.json`` (A17 round 4, the wording limitation): its sha256 must be the one C's
  ``export/evidence-files.SHA256SUMS`` (pinned, ``EVIDENCE_SUMS_SHA256``) lists for it; ``goal.command.speed_m_s``
  and ``goal.parameters.car_speed_m_s`` must equal the run's ``v_cmd``; the speed in the wording
  ``goal.source_wordings.task`` (exactly one "<number> m/s") is recorded per run (``wording``), with the job's
  sha256, so ``make_all`` counts the runs whose wording speed differs from the commanded speed.

Two directories, by controller (section 4.8: "``declared_path`` 和 ``rays_only`` 的数据放不同目录"; section 4.1:
the brake calibration is stored apart).  The 12 brake-calibration runs use the ``declared_path`` latch by design
(sections 1.4, 3.7), so they and their result file are the ``declared_path`` directory; ``rays_only`` holds only the
sweep (coarse, refinement, references) and gate runs.  ``analysis.wp8v2.measure_runs`` runs once on all 182 runs (the
frames stage: per run ``run_row`` with every telemetry- and event-based quantity of section 4.1 / 4.9 and the D6 stop
gaps, per brake-calibration run ``calibration_measure``) and its output is split by controller:

* ``RAYS_DIR`` (``data/v4/wp8v2/rays_only``): byte copies of ``grid.json`` and ``densify-plan.json``, and
  ``measured.json`` with the sweep and gate rows, their unused event types and runner attempts, the export header
  (everything but ``runs``), ``read_inputs``'s summary and the pins;
* ``DECLARED_DIR`` (``data/v4/wp8v2/declared_path``): the byte copy of ``calibration.json`` (C's result of the brake
  calibration) and ``measured.json`` with the 12 brake-calibration rows, their ``calibration_measure`` outputs, unused
  event types and runner attempts, and the pins.

Each row keeps its index in the export (``export_index``), so ``analysis/wp8v2_review.py`` puts the two back together
in the export's order and gets exactly the one-shot analysis.  The 77 MB export itself is not copied; ``make_all``
reads only the import and never ``/mnt/cold``.  Paths this exporter wrote earlier and no longer writes are listed in
``LEGACY_PATHS`` (now only ``rays_only/calibration.json``, from before the declared_path split); only those are removed
(MANIFEST entry and file, each removal printed), after checking they lie inside ``data/v4/wp8v2/``.  Every other entry
under ``data/v4/wp8v2/`` (for example a later import of eval_v4's grades) is kept.

Checks before anything is written (any failure prints a message and exits 1): the pinned sha256; the export header
names the pinned grid, densify plan and calibration file and the tool HEAD (not dirty), and its ``car_speed`` column
is the car/chassis planar speed hypot(vx, vz) (DEVIATIONS D6 reads the stop row from it); ``read_inputs``'s checks
(schemas, registration, counts, harness failures, unmeasurable runs, failed calibration series); the evidence
manifest is made from this export and lists the same runs with the same evidence sha256; every sweep and gate run is
``rays_only`` and every brake-calibration run ``declared_path``; every run has exactly one runner row.  Not part of
``make_all``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from analysis import wp8v2 as w
from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
WP8V2_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp8-v2")
REGISTRATION_DIR_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
OUTPUT_ROOT: Final = "data/v4/wp8v2"
RAYS_DIR: Final = "rays_only"
DECLARED_DIR: Final = "declared_path"
MEASURED_FILE: Final = "measured.json"
LEGACY_PATHS: Final = (f"{OUTPUT_ROOT}/{RAYS_DIR}/calibration.json",)  # written by 2905f6f / 3e27964, moved since
EVIDENCE_SUMS_SHA256: Final = "788f154f9187472773e5476053164ce4b8af1e3f4259bb37086eec52e3ce1f0b"  # export/evidence-files.SHA256SUMS
EVIDENCE_ROOT: Final = "/mnt/cold/scenelab-isarc27/v4/wp8-v2"  # the export's evidence paths are under this directory
WORDING_SPEED: Final = re.compile(r"(\d+(?:\.\d+)?)\s*m/s")
CAR_SPEED_SOURCE: Final = ("car/chassis", "hypot(vx, vz)")  # both must be in telemetry_sources.car_speed

EXPORT_SHA256: Final = "9c17031d46f0088e557079ad98574bdc67cebd4931cf63a3efc334db7a0e342a"
EVIDENCE_MANIFEST_SHA256: Final = "b36ae0972fc58c6bede19570af4184b1e3894e4e2344f48ee898e15d934ffe78"
GRID_SHA256: Final = "ecf642efa466590842de6e965c88b01ad58a328b6f2de782d0d56c34edb42291"
DENSIFY_SHA256: Final = "148061aeb4eb3aff889515f9b267595c0e0918b4bff681a08867768e0cd1757f"
CALIBRATION_SHA256: Final = "19aa26ae113780e650e36cbdea9c70ac5cad98a42169f0bd463771e1db6ba8bb"
REGISTRATION_SHA256: Final = w.SPEC_SHA256
DEVIATIONS_SHA256: Final = w.V2_DEVIATIONS_SHA256  # the prefix through D9
DEVIATIONS_BYTES: Final = w.V2_DEVIATIONS_BYTES
DEVIATIONS_THROUGH: Final = "D9"
TOOL_HEAD: Final = "685ae30a0b37ca99498d8bc1d4c345d6b84cb774"
# the runner's results.json per export header source (sha256 as the header records them)
RAW_RESULTS: Final = {
    "gate": ("gate/raw/results.json", "12990e13957b8fcddcf1eaac127b835ae5e19285535c9125a6a8207aa56b1639"),
    "grid": ("grid/raw/results.json", "40feae435e6fb5620c5ce773c3f8c159c1e2f9bf3827cf567654ed8f959930e0"),
    "densify": ("densify/raw/results.json", "e4a69a7da4391a45d893a9bbbbb27cb0235ad58e869be577d96ab486b374d562"),
    "brake-cal": ("brake-cal/raw/results.json", "fa02711c190000ab2745107339845899694ad9753958e3e3044cf5f4b659cfb2"),
}
EVIDENCE_MANIFEST_SCHEMA: Final = "isarc27-v4-wp8v2-evidence-manifest/v1"
COPIES: Final = {  # import path under OUTPUT_ROOT -> (path under --wp8v2-dir, pin name)
    f"{RAYS_DIR}/grid.json": ("grid/items/grid.json", "GRID_SHA256"),
    f"{RAYS_DIR}/densify-plan.json": ("densify/densify-plan.json", "DENSIFY_SHA256"),
    f"{DECLARED_DIR}/calibration.json": ("brake-cal/calibration.json", "CALIBRATION_SHA256"),
}
RUN_REF: Final = (f"Lane C WP8-sweep-v2 runs (gate, grid, densify, brake-cal) on the v4 runtime, exported by C's "
                  f"scripts/v4_wp8v2_export.py at {TOOL_HEAD[:8]}")
MEASURED_REF: Final = ("made by analysis/export_wp8v2.py: analysis.wp8v2.measure_runs on export/wp8v2-runs.json (the "
                       "frames stage), the runs of this directory's controller, with the runner's attempts")


class ExportError(ValueError):
    """The cold store does not hold the pinned WP8-sweep-v2 files, or they are inconsistent."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prefix_checked(path: Path, sha256: str, n_bytes: int) -> str:
    """An append-only file must start with the pinned prefix (its first ``n_bytes`` bytes have ``sha256``); returns
    the whole file's sha256 (recorded as the sha256 at export time)."""
    try:
        data = path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None
    if _sha256(data[:n_bytes]) != sha256 or len(data) < n_bytes:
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


def check_header(header: Mapping[str, Any]) -> None:
    """The export header names the pinned grid, densify plan, calibration file and raw results, and the tool HEAD."""
    named = {"grid": header.get("grid"), "densify_plan": header.get("densify_plan"),
             "calibration": (header.get("calibration") or {}).get("sha256")}
    pinned = {"grid": GRID_SHA256, "densify_plan": DENSIFY_SHA256, "calibration": CALIBRATION_SHA256}
    if named != pinned:
        raise ExportError(f"export header names {named}, not the pinned {pinned}")
    car_speed = (header.get("telemetry_sources") or {}).get("car_speed")
    if not isinstance(car_speed, str) or not all(part in car_speed for part in CAR_SPEED_SOURCE):
        raise ExportError(f"export header telemetry_sources.car_speed {car_speed!r} is not the car/chassis planar "
                          "speed hypot(vx, vz) (DEVIATIONS D6 reads the stop row from it)")
    provenance = header.get("provenance") or {}
    if provenance.get("git_head") != TOOL_HEAD or provenance.get("dirty") is not False:
        raise ExportError(f"export header provenance {provenance.get('git_head')!r} (dirty "
                          f"{provenance.get('dirty')!r}), not the pinned tool HEAD {TOOL_HEAD} (clean)")
    sources = header.get("sources") or {}
    for name, (_rel, sha) in RAW_RESULTS.items():
        if (sources.get(name) or {}).get("sha256") != sha:
            raise ExportError(f"export header sources.{name}: sha256 {(sources.get(name) or {}).get('sha256')!r}, "
                              f"not the pinned {sha}")


def check_evidence_manifest(doc: Mapping[str, Any], runs: list[Mapping[str, Any]]) -> None:
    """Made from this export, the same runs, the same evidence directories and evidence sha256."""
    if doc.get("schema") != EVIDENCE_MANIFEST_SCHEMA or doc.get("source_export_sha256") != EXPORT_SHA256:
        raise ExportError("evidence-manifest.json: not the evidence manifest of the pinned export")
    listed = doc.get("runs")
    if not isinstance(listed, list):
        raise ExportError("evidence-manifest.json: no runs list")
    theirs = {r.get("run_id"): r for r in listed if isinstance(r, Mapping)}
    if len(theirs) != len(listed) or set(theirs) != {r["run_id"] for r in runs}:
        raise ExportError("evidence-manifest.json: its runs are not the export's runs")
    for r in runs:
        m = theirs[r["run_id"]]
        if m.get("evidence") != r.get("evidence") or m.get("evidence_sha256") != r.get("evidence_sha256"):
            raise ExportError(f"evidence-manifest.json: {r['run_id']} differs from the export's evidence")


def check_controllers(runs: list[Mapping[str, Any]]) -> None:
    """Section 4.8: the ray-only directory; brake calibration uses the declared_path latch (sections 1.4, 3.7)."""
    for r in runs:
        want = w.DECLARED_PATH if r.get("set") == w.BRAKE_CAL else w.RAYS_ONLY
        if r.get("controller") != want:
            raise ExportError(f"{r.get('run_id')}: controller {r.get('controller')!r} in set {r.get('set')!r}, not "
                              f"{want} (this import is the rays_only directory)")


def runner_attempts(raw: Mapping[str, Mapping[str, Any]], runs: list[Mapping[str, Any]]) -> list[dict]:
    """Per run the runner's ``attempts``, ``infra_retries`` and ``errored`` (the row of ``item_id``, ``seed``,
    ``launch``); every run must have exactly one row and every row a run."""
    rows: dict[str, dict] = {}
    for name, doc in raw.items():
        for row in doc.get("rows") or ():
            rid = f"{row.get('item_id')}-s{row.get('seed')}-l{row.get('launch')}"
            if rid in rows:
                raise ExportError(f"raw results: two rows for {rid}")
            rows[rid] = {"run_id": rid, "source": name, "attempts": row.get("attempts"),
                         "infra_retries": list(row.get("infra_retries") or []), "errored": row.get("errored")}
    ids = {r["run_id"] for r in runs}
    if set(rows) != ids:
        raise ExportError(f"raw results rows and export runs differ: rows only {sorted(set(rows) - ids)[:5]}, runs "
                          f"only {sorted(ids - set(rows))[:5]}")
    return [rows[k] for k in sorted(rows)]


def parse_sums(data: bytes) -> dict[str, str]:
    """C's evidence-files.SHA256SUMS: path (relative to the wp8-v2 directory) -> sha256."""
    out = {}
    for line in data.decode("utf-8").splitlines():
        sha, sep, rel = line.partition("  ")
        if not sep or len(sha) != 64:
            raise ExportError(f"evidence-files.SHA256SUMS: malformed line {line[:80]!r}")
        out[rel] = sha
    return out


def job_wording(wp8v2_dir: Path, run: Mapping[str, Any], sums: Mapping[str, str]) -> dict:
    """The run's job.json (sha256 as C's SUMS lists it): commanded speed (== v_cmd) and the speed in its wording."""
    rid = run["run_id"]
    try:
        rel = (Path(str(run.get("evidence"))) / "job.json").relative_to(EVIDENCE_ROOT).as_posix()
    except ValueError:
        raise ExportError(f"{rid}: evidence {run.get('evidence')!r} is not under {EVIDENCE_ROOT}") from None
    if rel not in sums:
        raise ExportError(f"{rid}: {rel} is not in evidence-files.SHA256SUMS")
    job = _json(_checked(wp8v2_dir / rel, sums[rel]), f"{rid} job.json")
    goal = job.get("goal") or {}
    command = (goal.get("command") or {}).get("speed_m_s")
    parameter = (goal.get("parameters") or {}).get("car_speed_m_s")
    if command != run["v_cmd"] or parameter != run["v_cmd"]:
        raise ExportError(f"{rid}: job.json speeds {command!r} / {parameter!r} are not v_cmd {run['v_cmd']!r}")
    task = (goal.get("source_wordings") or {}).get("task")
    found = WORDING_SPEED.findall(task) if isinstance(task, str) else []
    if len(found) != 1:
        raise ExportError(f"{rid}: job.json wording {task!r} does not name exactly one speed")
    return {"run_id": rid, "job_sha256": sums[rel], "command_speed_m_s": command,
            "wording_speed_m_s": float(found[0]), "wording_sha256": _sha256(task.encode("utf-8"))}


def restart_detail(wp8v2_dir: Path, run: Mapping[str, Any], row: Mapping[str, Any], sums: Mapping[str, str],
                   cfg: w.Section3) -> dict:
    """A17b, for a run D6 lists as ``restarted`` (car speed back at 0.1 m/s or more after the 0.1 m/s stop row): the
    car's motion (``analysis.wp8v2.rebound_motion`` on the telemetry rows) and, from the run's
    ``actuator_steps.jsonl`` (sha256 as C's evidence-files.SHA256SUMS lists it), the motor and brake torques from the
    stop row to the last row at 0.1 m/s or more and to the episode's end, and the ``latch_cleared`` events."""
    rid = run["run_id"]
    main = row["m"]["stop_gap"]["main"]
    frames = w.parse_frames(run["frames"], cfg.telemetry, cfg.frame_dt_s)
    motion = w.rebound_motion(frames, main["stop_row_frame"], run["car_yaw_deg"])
    if motion is None:
        raise ExportError(f"{rid}: listed as restarted but no row is back at 0.1 m/s")
    rel = (Path(str(run["evidence"])) / "actuator_steps.jsonl").relative_to(EVIDENCE_ROOT).as_posix()
    if rel not in sums:
        raise ExportError(f"{rid}: {rel} is not in evidence-files.SHA256SUMS")
    data = _checked(wp8v2_dir / rel, sums[rel])
    steps = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
    if not steps or steps[0].get("type") != "header":
        raise ExportError(f"{rid}: actuator_steps.jsonl has no header line")
    limits = steps[0].get("limits") or {}
    t_from = motion["interval"]["from_t_s"]
    try:
        interval = w.actuator_window(steps, t_from, motion["interval"]["to_t_s"], cfg.frame_dt_s)
        to_end = w.actuator_window(steps, t_from, None, cfg.frame_dt_s)
    except w.Wp8v2Error as error:
        raise ExportError(f"{rid}: {error}") from None
    cleared = [e["t"] for e in run["events"] if e.get("type") == "latch_cleared"]
    return {"run_id": rid, "actuator_sha256": sums[rel], "motion": motion,
            "torque": {"interval": interval, "to_end": to_end,
                       "brake_limit_nm": min(v for k, v in limits.items() if "_brake_" in k),
                       "motor_limit_nm": min(v for k, v in limits.items() if "_motor_" in k)},
            "latch_cleared_t_s": cleared,
            "latch_cleared_in_interval": [t for t in cleared if t_from - cfg.frame_dt_s <= t <= motion["interval"]["to_t_s"]]}


def _dumps(doc: Mapping[str, Any]) -> bytes:
    return (json.dumps(doc, sort_keys=True, allow_nan=False, ensure_ascii=False, separators=(",", ":")) + "\n").encode()


def build(wp8v2_dir: Path, registration_dir: Path) -> dict[str, bytes]:
    """Import path (under ``OUTPUT_ROOT``) -> bytes, after every check (``ExportError`` otherwise)."""
    _checked(registration_dir / "WP8-sweep-v2.md", REGISTRATION_SHA256)
    deviations_at_export = prefix_checked(registration_dir / "WP8-sweep-v2-DEVIATIONS.md", DEVIATIONS_SHA256,
                                          DEVIATIONS_BYTES)
    export_path = wp8v2_dir / "export/wp8v2-runs.json"
    export_bytes = _checked(export_path, EXPORT_SHA256)
    evidence = _json(_checked(wp8v2_dir / "export/evidence-manifest.json", EVIDENCE_MANIFEST_SHA256),
                     "evidence-manifest.json")
    copies = {name: _checked(wp8v2_dir / rel, globals()[pin]) for name, (rel, pin) in COPIES.items()}
    raw = {name: _json(_checked(wp8v2_dir / rel, sha), f"{name} results.json")
           for name, (rel, sha) in RAW_RESULTS.items()}
    export = _json(export_bytes, "wp8v2-runs.json")
    shas = {"export": EXPORT_SHA256, "grid": GRID_SHA256, "densify_plan": DENSIFY_SHA256,
            "calibration": CALIBRATION_SHA256}
    try:
        inputs = w.read_inputs(export, _json(copies[f"{RAYS_DIR}/grid.json"], "grid.json"),
                               _json(copies[f"{RAYS_DIR}/densify-plan.json"], "densify-plan.json"),
                               _json(copies[f"{DECLARED_DIR}/calibration.json"], "calibration.json"), shas)
    except w.Wp8v2Error as error:
        raise ExportError(f"read_inputs: {error}") from None
    runs = inputs["runs"]
    check_header(inputs["header"])
    check_evidence_manifest(evidence, runs)
    check_controllers(runs)
    attempts = runner_attempts(raw, runs)
    sums = parse_sums(_checked(wp8v2_dir / "export/evidence-files.SHA256SUMS", EVIDENCE_SUMS_SHA256))
    wording = [job_wording(wp8v2_dir, r, sums) for r in runs]
    try:
        stage = w.measure_runs(runs, inputs["cfg"])
    except w.Wp8v2Error as error:
        raise ExportError(f"measure_runs: {error}") from None
    rebound = [restart_detail(wp8v2_dir, r, row, sums, inputs["cfg"]) for r, row in zip(runs, stage["rows"])
               if (row.get("m") or {}).get("stop_gap", {}).get("main", {}).get("restarted")]
    pins = {"export_sha256": EXPORT_SHA256, "evidence_manifest_sha256": EVIDENCE_MANIFEST_SHA256,
            "grid_sha256": GRID_SHA256, "densify_plan_sha256": DENSIFY_SHA256,
            "calibration_sha256": CALIBRATION_SHA256, "registration_sha256": REGISTRATION_SHA256,
            "deviations_sha256": DEVIATIONS_SHA256, "deviations_bytes": DEVIATIONS_BYTES,
            "deviations_through": DEVIATIONS_THROUGH, "deviations_sha256_at_export": deviations_at_export,
            "tool_head": TOOL_HEAD, "raw_results_sha256": {k: sha for k, (_r, sha) in RAW_RESULTS.items()},
            "evidence_sums_sha256": EVIDENCE_SUMS_SHA256}
    out = dict(copies)
    for directory, controller in ((RAYS_DIR, w.RAYS_ONLY), (DECLARED_DIR, w.DECLARED_PATH)):
        index = [i for i, r in enumerate(runs) if r["controller"] == controller]
        ids = {runs[i]["run_id"] for i in index}
        part = {
            "schema_version": stage["schema_version"],
            "controller": controller,
            "export_index": index,
            "rows": [stage["rows"][i] for i in index],
            "calibration_runs": [c for c in stage["calibration_runs"] if c["run_id"] in ids],
            "unused_event_types": w.unused_event_types([runs[i] for i in index], inputs["cfg"]),
            "runner": [a for a in attempts if a["run_id"] in ids],
            "wording": [wording[i] for i in index],
            "rebound": [x for x in rebound if x["run_id"] in ids],
            "pins": pins,
        }
        if controller == w.RAYS_ONLY:
            part.update({"export_header": inputs["header"], "export_summary": inputs["summary"]})
        out[f"{directory}/{MEASURED_FILE}"] = _dumps(part)
    return dict(sorted(out.items()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--wp8v2-dir", type=Path, default=WP8V2_DIR_DEFAULT)
    parser.add_argument("--registration-dir", type=Path, default=REGISTRATION_DIR_DEFAULT)
    args = parser.parse_args(argv)
    try:
        files = build(args.wp8v2_dir, args.registration_dir)
    except (ExportError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"export_wp8v2: {error!r}", file=sys.stderr)
        return 1
    deviations = args.registration_dir / "WP8-sweep-v2-DEVIATIONS.md"
    extra = {
        "registration_sha256": REGISTRATION_SHA256,
        "deviations_sha256": DEVIATIONS_SHA256,
        "deviations_bytes": DEVIATIONS_BYTES,
        "deviations_pin": "prefix (append-only file)",
        "deviations_through": DEVIATIONS_THROUGH,
        "deviations_sha256_at_export": _sha256(deviations.read_bytes()),
        "export_sha256": EXPORT_SHA256,
        "evidence_manifest_sha256": EVIDENCE_MANIFEST_SHA256,
        "tool_head": TOOL_HEAD,
        "evidence_sums_sha256": EVIDENCE_SUMS_SHA256,
    }
    labels = {RAYS_DIR: {"controller": w.RAYS_ONLY, "contents": "sweep (coarse, refinement, references) and gate runs"},
              DECLARED_DIR: {"controller": w.DECLARED_PATH,
                             "contents": "brake calibration (the declared_path latch by design, sections 1.4, 3.7; "
                                         "stored apart, sections 4.1, 4.8)"}}
    manifest = args.root / "data/MANIFEST.json"
    root = args.root / OUTPUT_ROOT
    written = {f"{OUTPUT_ROOT}/{rel}" for rel in files}
    for removed in prune_legacy(manifest, args.root, written):
        print(f"export_wp8v2: removed the legacy path {removed} (MANIFEST entry and file)")
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if rel.endswith(MEASURED_FILE):
            ref, original = MEASURED_REF, str(args.wp8v2_dir / "export/wp8v2-runs.json")
        else:
            ref, original = RUN_REF, str(args.wp8v2_dir / COPIES[rel][0])
        add_entry(manifest, path, repo=REPO_SLUG, ref=ref, original_path=original,
                  extra={**extra, **labels[rel.split("/", 1)[0]]})
    return 0


def prune_legacy(manifest: Path, root: Path, written: set[str]) -> list[str]:
    """Removes the ``LEGACY_PATHS`` this run does not write (their MANIFEST entries and files) and returns them; each
    must resolve inside ``root / OUTPUT_ROOT`` (``ExportError`` otherwise).  Nothing else is touched."""
    base = (root / OUTPUT_ROOT).resolve()
    doc = json.loads(manifest.read_text()) if manifest.exists() else {"files": {}}
    removed = []
    for key in LEGACY_PATHS:
        if key in written:
            continue
        path = (root / key).resolve()
        if not path.is_relative_to(base) or path == base:
            raise ExportError(f"legacy path {key} is not inside {OUTPUT_ROOT}/")
        present = key in doc["files"] or path.exists()
        doc["files"].pop(key, None)
        path.unlink(missing_ok=True)
        if present:
            removed.append(key)
    if removed and manifest.exists():
        manifest.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    return removed


if __name__ == "__main__":
    raise SystemExit(main())
