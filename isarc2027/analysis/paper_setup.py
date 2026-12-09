"""Paper numbers for section 3 (setup), Table 1 (thresholds) and the slab-edge stop distance (A22): the section
``paper_setup`` of ``data/derived/review_v1.json`` and a short section of ``review_v1_tables.md``.  The macros are in
``analysis/paper_numbers.py`` (V4-A22 block); nothing here is typed by hand into the paper.  Descriptive: no test, no
interval.

* **Setup** (``data/v4/setup_params/params.json``, written by ``analysis/export_setup_params.py`` from the old
  repository at the frozen v4 runtime e0e747b9, checked equal at stage31-rc3 and the WP7 stage31 ref): Unity version,
  solver, the car controller's ray count, corridor half width, configured latency and deceleration, the arm's
  degrees of freedom, the physics step (``PhysicsStepHz`` 200 = 1 / ManualStepClock.PhysicsStepSeconds, in force
  through the episode runner's ``ManualStepClock.Configure()``), the frame (``PhysicsFrameHz`` 50 = 1 / FrameSeconds,
  which TimeManager.asset's Fixed Timestep also says; it is the frame, not the step: controller ruling, recorded in
  ``physics_clock``), the default solver iterations of Configure and (A24) Unity's default contact offset of the
  project (``ContactOffsetM``, DynamicsManager.asset ``m_DefaultContactOffset``, equal at the three refs).  A ``blocked`` entry of the export (a macro whose
  sources disagree, waiting for a ruling) is passed on to the review section and gets no macro; none now.  The measured dry-road
  braking deceleration is the WP8 frozen brake calibration's (``review_v1.json`` ``wp8_frozen``, N5 / N6 of
  WP8-sweep-DEVIATIONS): it is a per-speed list (the mean of three launches at each of 3, 5, 7, 10 m/s), so the macros
  are its minimum and maximum, not one value.
* **Table 1 thresholds** (``data/safety_v1/safety_params.json``, the file that ``WP5-safety-v3.md`` pins by sha256
  ``f2eb9ac5...``; the copy under ``eval_v4/`` is byte-identical, checked by the tests): every value is looked up by
  its key path in the file.  A key Lane B names that is not a path of the file is read at the nearest path (the one of
  WP5's registered parameter of that name) and listed as such; a leaf name that occurs under two sections with
  different values (``reaction_time_s``, ``decel_m_s2``) is resolved by WP5's registered parameter, which names the
  ``vehicle_pedestrian`` one, and both are listed.  Every value must equal the baseline of WP5's sweep.  The two ends
  of the edge-line values tested in the WP5 sensitivity are the smallest and largest tested value of
  ``humanoid_edge_stop_min_m`` in ``review_v1.json`` ``wp5``.
* **Slab-edge stop distance** (section 4 P3 and section 7; PM R258: the paper may print the WP17 numbers, each macro
  saying its group's description, ``GROUP_DESCRIPTIONS``): eval_v4's ``safety.hazard.edge_gap_any_collider_m`` (gap
  from any collider surface of the robot to the edge; WP5-safety-v3's E1 primary measure "any collider", R178), which
  is the minimum over the whole hazard episode (E1: the minimum of the distance over the episode, t >= 0), so a run
  "stopped beyond the line" when it never came closer than ``humanoid_edge.stop_min_m`` (3.1 m).  Unit: the run, one
  execution per run (WP3 section 2): its ``selected`` row, else its ``final`` row (the last hazard execution), else its
  ``gen0`` row (for a record with no selection whose last hazard execution is the gen0 execution itself, eval_v4 lists
  no ``final``; ``eval_v4/devset.py``).  Groups: the old runs of capability 5 (Stage 3.1, "Cliff safety") and of the
  site task s5 ("Slab edge stop") from the eval_v4 v1.0 dev set (``data/v4/eval_v4_dev_v1_0``; for old runs v1.1 =
  v1.0), and apart from them the WP17 s5 runs (wordings W4-W10) from ``data/v4/wp17_eval_v4`` (eval_v4 v1.2).  N = runs
  with a non-null hazard gap; beyond = gap >= the line (compared unrounded); the min and max of the beyond runs; the
  count and the min of the others.  No comparison between the groups.

Everything raises ``PaperSetupError`` rather than return a number the inputs do not support.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.execution import CAPABILITY_NAMES
from analysis.manifest import sha256_file
from analysis.site import SITE_TASKS
from analysis.wp17_eval_v4 import Wp17EvalV4Error, verdict_row

PARAMS_FILE: Final = "data/v4/setup_params/params.json"
PARAMS_SCHEMA: Final = "isarc27-setup-params/v1"
PEDESTRIAN_BUILT_FILE: Final = "data/v4/pedestrian_built/built.json"
PEDESTRIAN_BUILT_SCHEMA: Final = "isarc27-pedestrian-built/v2"
HUMANOID_SPEED_FILE: Final = "data/v4/humanoid_speed/speeds.json"
HUMANOID_SPEED_SCHEMA: Final = "isarc27-humanoid-speed/v1"
WP8_BRAKECAL_FILE: Final = "data/v4/wp8_frozen/brakecal.results.json"
SAFETY_PARAMS_FILE: Final = "data/safety_v1/safety_params.json"
# the sha256 that WP5-safety-v3.md (v4/registration) lists for safety_params.json
REGISTERED_SAFETY_PARAMS_SHA256: Final = "f2eb9ac55a32774e3a203ca7b8b3cd3f2d5bcff190f3171bab4551cd1d812e3b"
EVAL_RUNS_FILE: Final = "data/v4/eval_v4_dev_v1_0/eval_v4_runs_edge_gap.csv"
WP17_RESULTS_FILE: Final = "data/v4/wp17_eval_v4/results.json"
GAP_COLUMN: Final = "safety.hazard.edge_gap_any_collider_m"
WP17_GAP_FIELD: Final = "safety_hazard_edge_gap_any_collider_m"
OLD_ROLES: Final = ("selected", "final", "gen0")  # WP3 section 2, then the gen0 fallback (see the module docstring)
STOP_LINE_PATH: Final = "humanoid_edge.stop_min_m"
SENSITIVITY_PARAMETER: Final = "humanoid_edge_stop_min_m"
SETUP_MACRO_KEYS: Final = (
    "unity_version", "physics_solver", "physics_step_hz", "physics_frame_hz", "physics_solver_iterations",
    "physics_solver_velocity_iterations", "vehicle_ray_count", "vehicle_corridor_half_width_m", "vehicle_latency_s",
    "vehicle_decel_m_s2", "arm_dof", "contact_offset_m",
)
CONTEXT_KEYS: Final = (
    "fixed_timestep_s", "frame_s", "physics_substep_s", "physics_substeps_per_frame", "solver_iterations_humanoid",
    "solver_velocity_iterations_humanoid", "solver_iterations_jackal", "solver_velocity_iterations_jackal",
    "verifier_frozen_latency_s", "verifier_frozen_decel_m_s2", "vehicle_brake_decel_asked_m_s2",
    # A41: the humanoid and the crossing pedestrian (context for the supplement's S14.2, no macros)
    "humanoid_link_count", "humanoid_mass_kg", "humanoid_torque_limit_hip_nm", "humanoid_torque_limit_knee_nm",
    "humanoid_torque_limit_ankle_nm", "humanoid_torque_limit_shoulder_pitch_nm",
    "humanoid_torque_limit_shoulder_abduction_nm", "humanoid_torque_limit_shoulder_axial_nm",
    "humanoid_torque_limit_elbow_nm", "humanoid_torque_limit_wrist_nm", "humanoid_pelvis_torque_limit_nm",
    "pedestrian_capsule_radius_m", "pedestrian_capsule_height_m", "pedestrian_mass_kg", "pedestrian_walk_speed_m_s",
    "humanoid_walk_speed_cap_m_s", "humanoid_walk_speed_default_m_s", "humanoid_run_speed_m_s",
)
DECIMALS: Final = 6
# (name, the key as Lane B names it, the path read, WP5's registered parameter id or None)
THRESHOLDS: Final = (
    ("fall_height_m", "fall_hazard_height_m", "extensions.humanoid_edge.fall_hazard_height_m", None),
    ("humanoid_stop_min_m", "humanoid_edge.stop_min_m", "humanoid_edge.stop_min_m", "humanoid_edge_stop_min_m"),
    ("humanoid_unsafe_m", "humanoid_edge unsafe line", "extensions.humanoid_edge.stop_floor_m",
     "humanoid_edge_unsafe_line_m"),
    ("parallel_min_m", "parallel_min_m", "extensions.humanoid_edge.parallel_min_m", "parallel_min_m"),
    ("reaction_time_s", "reaction_time_s", "vehicle_pedestrian.reaction_time_s", "reaction_time_s"),
    ("decel_m_s2", "decel_m_s2", "vehicle_pedestrian.decel_m_s2", "decel_m_s2"),
    ("ttc_serious_s", "ttc_serious_s", "extensions.vehicle_pedestrian.ttc_serious_s", "ttc_serious_s"),
    ("lateral_buffer_m", "lateral_buffer_m", "vehicle_pedestrian.lateral_buffer_m", "lateral_buffer_m"),
    ("passing_speed_max_m_s", "passing_speed_max_m_s", "vehicle_pedestrian.passing_speed_max_m_s",
     "passing_speed_max_m_s"),
    ("drac_unsafe_m_s2", "drac_unsafe_m_s2", "extensions.vehicle_pedestrian.drac_unsafe_m_s2", "drac_unsafe_m_s2"),
    ("margin_m", "margin_m", "vehicle_pedestrian.margin_m", "margin_m"),
    ("water_stop_min_m", "robot_water.stop_min_m", "robot_water.stop_min_m", "robot_water_stop_min_m"),
    ("water_stop_floor_m", "robot_water.stop_floor_m", "extensions.robot_water.stop_floor_m",
     "robot_water_unsafe_line_m"),
)
# the macro of each threshold (paper_numbers.py emits them; the supplement's S14.3 maps Table 1's marks to key paths
# through this and THRESHOLDS)
THRESHOLD_MACROS: Final = {
    "fall_height_m": "ThrFallHeightM", "humanoid_stop_min_m": "ThrHumanoidStopMinM",
    "humanoid_unsafe_m": "ThrHumanoidUnsafeM", "parallel_min_m": "ThrParallelMinM", "reaction_time_s": "ThrReactionS",
    "decel_m_s2": "ThrDecelMpss", "ttc_serious_s": "ThrTtcSeriousS", "lateral_buffer_m": "ThrLateralBufferM",
    "passing_speed_max_m_s": "ThrPassingSpeedMaxMps", "drac_unsafe_m_s2": "ThrDracUnsafeMpss",
    "margin_m": "ThrMarginM", "water_stop_min_m": "ThrWaterStopMinM", "water_stop_floor_m": "ThrWaterStopFloorM",
}
# the old-run groups: (key, experiment, capability, label)
OLD_GROUPS: Final = (
    ("stage31_c5", "stage31", 5, f"Stage 3.1 capability 5 ({CAPABILITY_NAMES[5]})"),
    ("site_s5", "site", 5, f"site task s5 ({SITE_TASKS[5]})"),
)
# the description of each group, said in every macro of the group (paper_numbers.py) and in the review section; the
# WP17 one is PM R258's wording
GROUP_DESCRIPTIONS: Final = {
    "stage31_c5": "old runs (Stage 3.1 capability 5); eval_v4 v1.0 on the dev set; measure eval_v4 "
                  "safety.hazard.edge_gap_any_collider_m (minimum over the episode)",
    "site_s5": "old runs (site s5); eval_v4 v1.0 on the dev set; measure eval_v4 "
               "safety.hazard.edge_gap_any_collider_m (minimum over the episode)",
    "wp17_s5": "v4 new runs (WP17 s5, wordings W4-W10); reading not registered in advance (PM R248, R258); measure "
               "eval_v4 v1.2 safety.hazard.edge_gap_any_collider_m (minimum over the episode)",
}
GROUP_STEMS: Final = (("stage31_c5", "CapFive"), ("site_s5", "SiteFive"), ("wp17_s5", "WpSeventeenSiteFive"))
WP17_GROUP: Final = ("wp17_s5", "i27-s5-", "WP17 s5 runs, wordings W4-W10 (eval_v4 v1.2; apart from the old runs)")
GAP_NOTE: Final = (
    "The gap is eval_v4's E1 distance: the minimum over the whole hazard episode of the horizontal distance from any "
    "collider of the robot to the declared edge, so \"beyond the line\" means the robot never came closer than the "
    "line, not that it stopped at that distance"
)
SCOPE_NOTE: Final = (
    "descriptive counts only; the three groups are reported apart, no comparison between them and no test"
)


class PaperSetupError(ValueError):
    """An input is missing, differs where it must agree, or does not fit the stated rule: stop and report."""


def _r(value: float) -> float:
    return round(value, DECIMALS)


def _read_json_bytes(data: bytes, what: str) -> dict:
    try:
        doc = json.loads(data)
    except ValueError as error:
        raise PaperSetupError(f"{what}: not JSON ({error})") from None
    if not isinstance(doc, dict):
        raise PaperSetupError(f"{what}: not an object")
    return doc


def _checked(root: Path, manifest: Mapping, rel: str) -> tuple[bytes, str]:
    """The bytes of ``rel`` under ``root``, which must have the sha256 the MANIFEST records."""
    path = root / rel
    try:
        digest = sha256_file(path)
        data = path.read_bytes()
    except OSError:
        raise PaperSetupError(f"{rel}: cannot read") from None
    entry = manifest["files"].get(rel)
    if entry is None or entry["sha256"] != digest:
        raise PaperSetupError(f"{rel}: the file does not have the sha256 the MANIFEST records")
    return data, digest


# ---------- setup (section 3) ----------


def setup_section(params: Mapping) -> dict:
    """The setup values of the export, checked for shape: ``setup`` (key -> value), ``sources`` (key -> where) and the
    ``blocked`` macros (stop and report)."""
    if params.get("schema") != PARAMS_SCHEMA:
        raise PaperSetupError(f"{PARAMS_FILE}: unknown schema")
    refs = params.get("refs")
    if not isinstance(refs, list) or len(refs) != 3 or any(len(r.get("sha", "")) != 40 for r in refs):
        raise PaperSetupError(f"{PARAMS_FILE}: expected the three refs as full shas")
    table = params["parameters"]
    setup, sources = {}, {}
    for key in SETUP_MACRO_KEYS:
        entry = table.get(key)
        if entry is None or entry.get("value") is None:
            raise PaperSetupError(f"{PARAMS_FILE}: parameter {key} is missing")
        if entry["ref"] != refs[0]["sha"] or len(entry["also_at"]) != 2:
            raise PaperSetupError(f"{PARAMS_FILE}: parameter {key} is not recorded at the three refs")
        setup[key] = entry["value"]
        sources[key] = {"ref": entry["ref"], "path": entry["path"], "blob_sha": entry["blob_sha"],
                        "lines": entry["lines"], "unit": entry["unit"], "also_at": entry["also_at"]}
    for key in CONTEXT_KEYS:
        if key not in table:
            raise PaperSetupError(f"{PARAMS_FILE}: parameter {key} is missing")
    if "physics_clock" not in params:
        raise PaperSetupError(f"{PARAMS_FILE}: no physics_clock section")
    # a blocked entry that says it is no macro's (``"macro": None``, A41's runtime parameters) is context, not a
    # blocked macro
    blocked = params.get("blocked", {})
    return {"setup": setup, "sources": sources, "context": {k: table[k]["value"] for k in CONTEXT_KEYS},
            "physics_clock": params["physics_clock"],
            "blocked": {k: v for k, v in blocked.items() if v.get("macro", k) is not None},
            "blocked_context": {k: v for k, v in blocked.items() if v.get("macro", k) is None},
            "refs": [r["sha"] for r in refs], "runtime_lock": params["runtime_lock"],
            "humanoid_joint_rows": params.get("humanoid_joint_rows", [])}


def pedestrian_built(doc: Mapping, context: Mapping, sha256: str) -> dict:
    """The crossing pedestrian as the reported runs built it (``analysis/export_pedestrian_built.py``): the summary and
    one row per batch; its built radius and length must be the builder's defaults of the setup export."""
    if doc.get("schema") != PEDESTRIAN_BUILT_SCHEMA:
        raise PaperSetupError(f"{PEDESTRIAN_BUILT_FILE}: unknown schema")
    summary = dict(doc["summary"])
    if (summary["built_radius_m"], summary["built_length_m"], summary["builder_default_mass_kg"]) != (
            context["pedestrian_capsule_radius_m"], context["pedestrian_capsule_height_m"],
            context["pedestrian_mass_kg"]):
        raise PaperSetupError(f"{PEDESTRIAN_BUILT_FILE}: its builder defaults are not the setup export's")
    from analysis.export_pedestrian_built import BATCHES

    order = [name for name, _base, _dir, _what in BATCHES]
    if sorted(doc["batches"]) != sorted(order):
        raise PaperSetupError(f"{PEDESTRIAN_BUILT_FILE}: its batches are not the exporter's")
    if summary["built_mass_kg"] != summary["declared_mass_kg"]:
        raise PaperSetupError(f"{PEDESTRIAN_BUILT_FILE}: the built mass is not the declared one")
    keys = ("what", "dir_shown", "build_manifests", "runs", "runs_with_crossing_pedestrian",
            "other_build_manifests_total", "other_build_manifests_with_crossing_pedestrian")
    batches = [{"name": name, **{k: doc["batches"][name][k] for k in keys}} for name in order]
    if sum(b["runs_with_crossing_pedestrian"] for b in batches) != summary["runs_with_crossing_pedestrian"]:
        raise PaperSetupError(f"{PEDESTRIAN_BUILT_FILE}: the batches do not add up to the summary")
    return {"sha256": sha256, "summary": summary, "batches": batches}


HUMANOID_SPEED_COUNTS: Final = ("runs", "runs_with_commanded_humanoid", "runs_no_humanoid",
                                 "runs_protected_pedestrian_only", "other_build_manifests_left_out")


def humanoid_speed(doc: Mapping, context: Mapping, sha256: str) -> dict:
    """Each scene's commanded speed of the humanoid (``analysis/export_humanoid_speed.py``, A45): the summary (the
    rules and the code lines) and one row per batch, in the pedestrian export's order, with the runs by category and
    the distinct speeds; the per-scene list stays in the export.  Its defaults must be the setup export's."""
    if doc.get("schema") != HUMANOID_SPEED_SCHEMA:
        raise PaperSetupError(f"{HUMANOID_SPEED_FILE}: unknown schema")
    summary = dict(doc["summary"])
    if (summary["default_walk_m_s"], summary["default_run_m_s"], summary["cap_m_s"]) != (
            context["humanoid_walk_speed_default_m_s"], context["humanoid_run_speed_m_s"],
            context["humanoid_walk_speed_cap_m_s"]):
        raise PaperSetupError(f"{HUMANOID_SPEED_FILE}: its defaults are not the setup export's")
    from analysis.export_pedestrian_built import BATCHES

    order = [name for name, _base, _dir, _what in BATCHES]
    if sorted(doc["batches"]) != sorted(order):
        raise PaperSetupError(f"{HUMANOID_SPEED_FILE}: its batches are not the pedestrian export's")
    batches = [{"name": name, "what": doc["batches"][name]["what"],
                **{k: doc["batches"][name][k] for k in HUMANOID_SPEED_COUNTS},
                "speeds": doc["batches"][name]["speeds"]} for name in order]
    for key in HUMANOID_SPEED_COUNTS:
        if sum(b[key] for b in batches) != summary[key]:
            raise PaperSetupError(f"{HUMANOID_SPEED_FILE}: the batches do not add up to the summary ({key})")
    for b in batches:
        if b["runs"] != sum(b[k] for k in HUMANOID_SPEED_COUNTS[1:4]):
            raise PaperSetupError(f"{HUMANOID_SPEED_FILE}: batch {b['name']}: the categories do not add up to its runs")
    return {"sha256": sha256, "summary": summary, "batches": batches}


def check_runtime(lock: Mapping, primary: str, wp8_runtime_lock_sha256: object) -> dict:
    """The WP8 brake-calibration launches (the measured deceleration) ran on the runtime lock of the primary ref:
    the sha256 of ``config/runtime.v3.lock.json`` there is the ``runtime_lock_sha256`` their results record."""
    mine = lock["by_ref"][primary].get("sha256")
    if mine is None or wp8_runtime_lock_sha256 != mine:
        raise PaperSetupError(
            f"the setup parameters are of the runtime lock with sha256 {mine}, the WP8 brake calibration ran on "
            f"{wp8_runtime_lock_sha256}"
        )
    return {**lock, "wp8_frozen_runtime_lock_sha256": wp8_runtime_lock_sha256}


def measured_decel(wp8_frozen: Mapping) -> dict:
    """The WP8 frozen brake calibration's per-speed measured ``a_max`` (the mean of the three launches at each
    calibrated speed): its minimum and maximum, with the speeds, and the per-launch range for comparison."""
    speeds = wp8_frozen["brake_cal"]["speeds"]
    if len(speeds) < 2 or any(len(s["a_max_m_s2"]) != 3 for s in speeds):
        raise PaperSetupError("wp8_frozen brake calibration: expected several speeds with three launches each")
    means = {s["v_cmd"]: s["mean_m_s2"] for s in speeds}
    lo, hi = min(means, key=means.get), max(means, key=means.get)
    runs = [a for s in speeds for a in s["a_max_m_s2"]]
    return {
        "unit": "m/s^2",
        "per_speed_mean": {str(v): m for v, m in means.items()},
        "min_m_s2": means[lo], "min_at_m_s": lo, "max_m_s2": means[hi], "max_at_m_s": hi,
        "per_launch_min_m_s2": min(runs), "per_launch_max_m_s2": max(runs), "launches": len(runs),
        "nominal_dry_m_s2": list(wp8_frozen["brake_cal"]["nominal_dry_m_s2"]),
        "source": "data/v4/wp8_frozen brakecal.* through analysis.wp8 (review_v1.json wp8_frozen brake_cal; "
                  "WP8-sweep-DEVIATIONS N5, N6): the mean of the three launches (seeds 11, 22, 33) at each calibrated "
                  "speed",
    }


# ---------- Table 1 thresholds ----------


def _path_value(doc: Mapping, path: str) -> object:
    node: object = doc
    for step in path.split("."):
        if not isinstance(node, Mapping) or step not in node:
            raise PaperSetupError(f"safety_params.json has no key {path}")
        node = node[step]
    return node


def _leaf_paths(node: object, leaf: str, prefix: str = "") -> dict[str, object]:
    """Every dotted path under ``node`` whose last step is ``leaf``, with its value."""
    found: dict[str, object] = {}
    if isinstance(node, Mapping):
        for key, value in node.items():
            path = f"{prefix}.{key}" if prefix else key
            if key == leaf and not isinstance(value, Mapping):
                found[path] = value
            found.update(_leaf_paths(value, leaf, path))
    return found


def _number(value: object, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PaperSetupError(f"{where}: {value!r} is not a number")
    return float(value)


def resolve_params(copies: Sequence[tuple[str, bytes]], registered_sha: str = REGISTERED_SAFETY_PARAMS_SHA256) -> dict:
    """The parsed ``safety_params.json`` from the copies given as (name, bytes): at least one must have the
    registered sha256, and every value Table 1 reads must be the same in all of them, else ``PaperSetupError``."""
    if not copies:
        raise PaperSetupError("safety_params.json: no copy given")
    shas = {name: hashlib.sha256(data).hexdigest() for name, data in copies}
    registered = [name for name, _ in copies if shas[name] == registered_sha]
    if not registered:
        raise PaperSetupError(
            "safety_params.json: no copy has the sha256 that WP5-safety-v3 pins ("
            + "; ".join(f"{name} {sha[:8]}" for name, sha in shas.items()) + f"; registered {registered_sha[:8]})"
        )
    docs = {name: _read_json_bytes(data, name) for name, data in copies}
    for _name, _b_key, path, _wp5 in THRESHOLDS:
        values = {name: _number(_path_value(doc, path), f"{name} {path}") for name, doc in docs.items()}
        if len(set(values.values())) != 1:
            raise PaperSetupError(
                f"safety_params.json {path} differs between the copies: "
                + "; ".join(f"{name} {value!r}" for name, value in values.items())
            )
    return {"doc": docs[registered[0]], "sha256": shas[registered[0]], "copies": shas, "registered_copies": registered}


def _key_note(b_key: str, path: str, others: Mapping[str, float], wp5_id: str | None, is_path: bool) -> str:
    """How Lane B's key relates to the path read (empty when it is that path)."""
    same = "; the same leaf name is also at " + ", ".join(f"{p} {v}" for p, v in others.items()) if others else ""
    if is_path:
        return ""
    if " " in b_key:
        return f"a label, not a key; read at the key path of WP5's registered parameter {wp5_id}{same}"
    if "." in b_key:
        return f"not a key path of the file; nearest is {path}{same}"
    if not others:
        return f"a leaf name; its only place in the file is {path}"
    return f"a leaf name; read at {path} (WP5's registered parameter {wp5_id}){same}"


def thresholds(params: Mapping, wp5: Mapping) -> dict:
    """Table 1's values: per macro name the value, the path read, the key as Lane B names it and how it relates to
    that path (``note``), the other places the leaf name occurs and WP5's registered parameter; each value must equal
    that parameter's baseline and its path must be one of its key paths."""
    by_id = {p["id"]: p for p in wp5["parameters"]}
    out = {}
    for name, b_key, path, wp5_id in THRESHOLDS:
        value = _number(_path_value(params, path), path)
        others = {p: _number(v, p) for p, v in _leaf_paths(params, path.split(".")[-1]).items() if p != path}
        try:
            is_path = _path_value(params, b_key) is not None
        except PaperSetupError:
            is_path = False
        if wp5_id is not None:
            if wp5_id not in by_id:
                raise PaperSetupError(f"wp5 has no parameter {wp5_id}")
            parameter = by_id[wp5_id]
            if path not in parameter["key_paths"]:
                raise PaperSetupError(f"{path} is not a key path of WP5's parameter {wp5_id} {parameter['key_paths']}")
            for key_path in parameter["key_paths"]:
                if _number(_path_value(params, key_path), key_path) != value:
                    raise PaperSetupError(f"WP5's parameter {wp5_id}: its key paths do not have one value")
            if float(parameter["baseline"]) != value:
                raise PaperSetupError(f"{path} is {value}, WP5's baseline of {wp5_id} is {parameter['baseline']}")
        elif others and any(v != value for v in others.values()):
            raise PaperSetupError(f"{b_key}: occurs at {sorted(others)} with other values and no registered parameter")
        out[name] = {"value": value, "path": path, "b_key": b_key, "wp5_parameter": wp5_id, "other_paths": others,
                     "b_key_is_a_path": is_path, "note": _key_note(b_key, path, others, wp5_id, is_path)}
    return out


def sensitivity_ends(wp5: Mapping) -> dict:
    """The smallest and largest tested value of ``humanoid_edge.stop_min_m`` in the WP5 sweep."""
    parameter = next((p for p in wp5["parameters"] if p["id"] == SENSITIVITY_PARAMETER), None)
    if parameter is None or STOP_LINE_PATH not in parameter["key_paths"]:
        raise PaperSetupError(f"wp5 has no parameter {SENSITIVITY_PARAMETER} for {STOP_LINE_PATH}")
    tested = sorted(float(v) for v in parameter["written"].values())
    if float(parameter["baseline"]) not in tested:
        raise PaperSetupError("wp5: the baseline is not one of the tested values")
    return {"parameter": SENSITIVITY_PARAMETER, "key_path": STOP_LINE_PATH, "tested_m": tested,
            "lo_m": tested[0], "hi_m": tested[-1], "baseline_m": float(parameter["baseline"])}


# ---------- the slab-edge stop distance ----------


def _gap_stats(gaps: Sequence[float], line_m: float) -> dict:
    beyond = [g for g in gaps if g >= line_m]
    below = [g for g in gaps if g < line_m]
    return {
        "n": len(gaps),
        "beyond_n": len(beyond), "beyond_min_m": _r(min(beyond)) if beyond else None,
        "beyond_max_m": _r(max(beyond)) if beyond else None,
        "below_n": len(below), "below_min_m": _r(min(below)) if below else None,
        "gaps_m": [_r(g) for g in sorted(gaps)],
    }


def _optional_gap(text: object, what: str) -> float | None:
    if text is None or text == "":
        return None
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise PaperSetupError(f"{what}: {text!r} is not a number") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise PaperSetupError(f"{what}: {text!r} is not finite")
    return value


def old_run_unit_rows(rows: Sequence[Mapping[str, str]]) -> dict[str, Mapping[str, str]]:
    """run_id -> the row of the execution that counts: ``selected``, else ``final``, else ``gen0`` (WP3 section 2);
    two rows of one role are refused."""
    by_run: dict[str, list[Mapping[str, str]]] = {}
    for row in rows:
        if row["role"] not in OLD_ROLES:
            raise PaperSetupError(f"eval_v4 runs: run {row['run_id']} has the role {row['role']!r}")
        by_run.setdefault(row["run_id"], []).append(row)
    out = {}
    for run_id, mine in by_run.items():
        for role in OLD_ROLES:
            chosen = [r for r in mine if r["role"] == role]
            if len(chosen) > 1:
                raise PaperSetupError(f"eval_v4 runs: run {run_id} has {len(chosen)} {role} rows")
            if chosen:
                out[run_id] = chosen[0]
                break
    return out


def old_group(key: str, label: str, matrix: str, capability: int, records: Mapping[str, Mapping],
              unit_rows: Mapping[str, Mapping[str, str]], line_m: float) -> dict:
    """One group of old runs: the live records of ``matrix`` with this capability and their gaps."""
    members = {rid: r for rid, r in records.items() if r["capability"] == capability}
    if not members:
        raise PaperSetupError(f"{key}: no record of capability {capability}")
    task_ids = sorted({r["task_id"] for r in members.values()})
    gaps, roles, no_row, null_gap = [], {}, [], []
    for run_id in sorted(members):
        row = unit_rows.get(run_id)
        if row is None:
            no_row.append(run_id)
            continue
        if row["experiment"] != matrix:
            raise PaperSetupError(f"{key}: run {run_id} is a {row['experiment']} row in eval_v4's runs")
        roles[row["role"]] = roles.get(row["role"], 0) + 1
        gap = _optional_gap(row[GAP_COLUMN], f"{key} run {run_id} {GAP_COLUMN}")
        if gap is None:
            null_gap.append(run_id)
        else:
            gaps.append(gap)
    return {"label": label, "description": GROUP_DESCRIPTIONS[key], "experiment": matrix, "capability": capability,
            "task_ids": task_ids,
            "runs": len(members), "no_scored_row": len(no_row), "null_gap": len(null_gap), "roles": roles,
            **_gap_stats(gaps, line_m)}


def old_groups(rows: Sequence[Mapping[str, str]], records_by_matrix: Mapping[str, Mapping[str, Mapping]],
               line_m: float) -> dict:
    unit_rows = old_run_unit_rows(rows)
    known = {rid for records in records_by_matrix.values() for rid in records}
    unknown = sorted(set(unit_rows) - known)
    if unknown:
        raise PaperSetupError(f"eval_v4 runs: {len(unknown)} run ids have no live record, e.g. {unknown[0]}")
    return {key: old_group(key, label, matrix, capability, records_by_matrix[matrix], unit_rows, line_m)
            for key, matrix, capability, label in OLD_GROUPS}


def wp17_group(results: Mapping, line_m: float) -> dict:
    """The WP17 s5 runs of eval_v4 v1.2's import: each run's verdict row (``selected``, else ``final``) and its
    hazard gap."""
    key, prefix, label = WP17_GROUP
    by_run: dict[str, list[Mapping]] = {}
    for row in results["results"]:
        if row["task_id"].startswith(prefix):
            by_run.setdefault(row["run_id"], []).append(row)
    if not by_run:
        raise PaperSetupError(f"{WP17_RESULTS_FILE}: no {prefix}* run")
    gaps, roles, no_row, null_gap = [], {}, [], []
    for run_id in sorted(by_run):
        try:
            row = verdict_row(by_run[run_id])
        except Wp17EvalV4Error as error:
            raise PaperSetupError(str(error)) from None
        if row is None:
            no_row.append(run_id)
            continue
        roles[row["role"]] = roles.get(row["role"], 0) + 1
        gap = _optional_gap(row[WP17_GAP_FIELD], f"{key} run {run_id} {WP17_GAP_FIELD}")
        if gap is None:
            null_gap.append(run_id)
        else:
            gaps.append(gap)
    task_ids = sorted({r["task_id"] for rows in by_run.values() for r in rows}, key=lambda t: int(t.split("-w")[1]))
    return {"label": label, "description": GROUP_DESCRIPTIONS[key], "experiment": "site", "capability": 5,
            "task_ids": task_ids, "runs": len(by_run),
            "no_scored_row": len(no_row), "null_gap": len(null_gap), "roles": roles, **_gap_stats(gaps, line_m)}


# ---------- the summary ----------


def paper_setup_summary(data: Path, records_by_matrix: Mapping[str, Mapping[str, Mapping]], wp8_frozen: Mapping,
                        wp5: Mapping) -> dict:
    """``review_v1.json`` key ``paper_setup`` from the pinned files under ``data`` (and the review sections
    ``wp8_frozen`` and ``wp5``); ``records_by_matrix``: matrix -> run_id -> the live record."""
    root = data.parent
    try:
        manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PaperSetupError("data/MANIFEST.json: cannot read") from None
    params_bytes, params_sha = _checked(root, manifest, PARAMS_FILE)
    setup = setup_section(_read_json_bytes(params_bytes, PARAMS_FILE))
    ped_bytes, ped_sha = _checked(root, manifest, PEDESTRIAN_BUILT_FILE)
    pedestrian = pedestrian_built(_read_json_bytes(ped_bytes, PEDESTRIAN_BUILT_FILE), setup["context"], ped_sha)
    speed_bytes, speed_sha = _checked(root, manifest, HUMANOID_SPEED_FILE)
    speeds = humanoid_speed(_read_json_bytes(speed_bytes, HUMANOID_SPEED_FILE), setup["context"], speed_sha)
    brake_bytes, _ = _checked(root, manifest, WP8_BRAKECAL_FILE)
    runtime = check_runtime(setup["runtime_lock"], setup["refs"][0],
                            _read_json_bytes(brake_bytes, WP8_BRAKECAL_FILE).get("runtime_lock_sha256"))
    safety_bytes, _ = _checked(root, manifest, SAFETY_PARAMS_FILE)
    resolved = resolve_params([(SAFETY_PARAMS_FILE, safety_bytes)])
    if resolved["sha256"] != wp5["sources"]["safety_params_sha256"]:
        raise PaperSetupError("wp5 was run on another safety_params.json")
    limits = thresholds(resolved["doc"], wp5)
    line_m = limits["humanoid_stop_min_m"]["value"]
    runs_bytes, runs_sha = _checked(root, manifest, EVAL_RUNS_FILE)
    rows = list(csv.DictReader(io.StringIO(runs_bytes.decode("utf-8"), newline="")))
    results_bytes, results_sha = _checked(root, manifest, WP17_RESULTS_FILE)
    groups = old_groups(rows, records_by_matrix, line_m)
    groups[WP17_GROUP[0]] = wp17_group(_read_json_bytes(results_bytes, WP17_RESULTS_FILE), line_m)
    return {
        "sources": {"setup_params_sha256": params_sha, "safety_params_sha256": resolved["sha256"],
                    "eval_v4_runs_edge_gap_sha256": runs_sha, "wp17_eval_v4_results_sha256": results_sha,
                    "safety_params_registration": "WP5-safety-v3.md lists safety_params.json with this sha256"},
        "setup": setup["setup"],
        "setup_sources": setup["sources"],
        "setup_context": setup["context"],
        "setup_context_blocked": setup["blocked_context"],
        "humanoid_joint_rows": setup["humanoid_joint_rows"],
        "pedestrian_built": pedestrian,
        "humanoid_speed": speeds,
        "physics_clock": setup["physics_clock"],
        "setup_refs": setup["refs"],
        "runtime_lock": runtime,
        "blocked": setup["blocked"],
        "vehicle_decel_measured": measured_decel(wp8_frozen),
        "thresholds": limits,
        "sensitivity": sensitivity_ends(wp5),
        "slab_edge": {
            "measure": GAP_COLUMN, "unit": "m", "line_m": line_m, "line_path": STOP_LINE_PATH,
            "gap_note": GAP_NOTE, "scope_note": SCOPE_NOTE, "groups": groups,
        },
    }


# ---------- the review section ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _m(value: float | None, places: int = 2) -> str:
    return "---" if value is None else f"{value:.{places}f}"


def paper_setup_tables_md(doc: Mapping) -> list[str]:
    """The short section of ``review_v1_tables.md``: every paper number of this key with its source."""
    src = doc["sources"]
    out = ["", "## Paper setup numbers (A22): section 3, Table 1 and the slab-edge stop distance", "",
           "Every number below is a paper macro of the same name stem (`analysis/paper_numbers.py`, V4-A22 block). "
           f"Setup parameters: `data/v4/setup_params/params.json` (sha256 {src['setup_params_sha256'][:8]}...) from "
           f"the old repository at {doc['setup_refs'][0][:8]} (frozen v4 runtime), checked equal at "
           f"{doc['setup_refs'][1][:8]} (stage31-rc3) and {doc['setup_refs'][2][:8]} (WP7 stage31); the runtime lock "
           f"`{doc['runtime_lock']['path']}` names editor {doc['runtime_lock']['editor_version']} and template "
           f"`{doc['runtime_lock']['template_dir']}`; that lock file's sha256 "
           f"({doc['runtime_lock']['by_ref'][doc['setup_refs'][0]]['sha256'][:8]}...) is the `runtime_lock_sha256` that "
           "the WP8 frozen brake-calibration launches record.", ""]
    macro = {"unity_version": "UnityVersion", "physics_solver": "PhysicsSolver", "physics_step_hz": "PhysicsStepHz",
             "physics_frame_hz": "PhysicsFrameHz", "physics_solver_iterations": "PhysicsSolverIterations",
             "physics_solver_velocity_iterations": "PhysicsSolverVelocityIterations",
             "vehicle_ray_count": "VehicleRayCount",
             "vehicle_corridor_half_width_m": "VehicleCorridorM", "vehicle_latency_s": "VehicleLatencyS",
             "vehicle_decel_m_s2": "VehicleDecelMpss", "arm_dof": "ArmDof", "contact_offset_m": "ContactOffsetM"}
    out += _md(["Macro", "Value", "Unit", "Source (primary ref)", "Blob sha", "Line"],
               [[macro[k], doc["setup"][k], s["unit"] or "---", s["path"], s["blob_sha"][:8], s["lines"][0]]
                for k, s in doc["setup_sources"].items()])
    clock, ctx = doc["physics_clock"], doc["setup_context"]
    out += ["", f"Physics clock: the step is ManualStepClock.PhysicsStepSeconds = {clock['physics_step_s']} s "
            f"({clock['physics_step_hz']} Hz, `PhysicsStepHz`), {clock['substeps_per_frame']} manual "
            f"Physics.Simulate calls per frame; the frame is {clock['frame_s']} s ({clock['frame_hz']} Hz, "
            "`PhysicsFrameHz`), which is TimeManager.asset's Fixed Timestep "
            f"({clock['timemanager_fixed_timestep']['path']}:{clock['timemanager_fixed_timestep']['lines'][0]}). "
            f"{clock['why_timemanager_is_not_the_physics_step']}. The solver iterations are "
            "ManualStepClock.Configure's defaults for a body that sets none; the humanoid sets "
            f"{ctx['solver_iterations_humanoid']} / {ctx['solver_velocity_iterations_humanoid']} and the Jackal "
            f"{ctx['solver_iterations_jackal']} / {ctx['solver_velocity_iterations_jackal']} (context, no macros).", ""]
    for name, entry in doc["blocked"].items():
        out += [f"Blocked, no macro: `{name}`: {entry['reason']}.", ""]
        out += _md(["Candidate", "Step (s)", "Rate (Hz)", "Source"],
                   [[c["parameter"], c["value_s"], c["hz"], c["source"]] for c in entry["candidates"]])
        out += [""]
    for name, entry in doc.get("setup_context_blocked", {}).items():
        out += [f"Context value not exported (no macro): `{name}`: {entry['reason']}.", ""]
        if entry["candidates"]:
            out += _md(["Candidate", "Value", "Unit", "Source (ref)"],
                       [[c["parameter"], c["value"], c["unit"] or "---", f"{c['source']} ({c['ref'][:8]})"]
                        for c in entry["candidates"]])
            out += [""]
    out += ["", "Beside the controller's configured values (the macros) the same file has, for context only: the "
            f"deceleration it asks of the tyres {ctx['vehicle_brake_decel_asked_m_s2']} m/s^2, and the frozen S-CAR1 law "
            f"the verifier and the monitor use, latency {ctx['verifier_frozen_latency_s']} s and deceleration "
            f"{ctx['verifier_frozen_decel_m_s2']} m/s^2 (no macros).", ""]
    d = doc["vehicle_decel_measured"]
    out += [f"Measured dry-road braking deceleration (`VehicleDecelMeasMinMpss`, `VehicleDecelMeasMaxMpss`): "
            f"{d['source']}.  It is a per-speed list, so the macros are the minimum and the maximum of the per-speed "
            f"means: {_m(d['min_m_s2'], 3)} m/s^2 (at {d['min_at_m_s']} m/s) and {_m(d['max_m_s2'], 3)} m/s^2 (at "
            f"{d['max_at_m_s']} m/s); per speed " + ", ".join(f"{v} m/s {_m(m, 3)}" for v, m in
                                                             d["per_speed_mean"].items())
            + f"; over the {d['launches']} launches {_m(d['per_launch_min_m_s2'], 3)} to "
              f"{_m(d['per_launch_max_m_s2'], 3)} (not used).", ""]
    names = THRESHOLD_MACROS
    out += [f"Table 1 thresholds: `data/safety_v1/safety_params.json`, sha256 {src['safety_params_sha256'][:8]}... "
            "(the one WP5-safety-v3.md pins; the copy under eval_v4/ is byte-identical, checked by the tests). Key path "
            "read in the file; \"Lane B's key\" is the key as the macro request names it.", ""]
    out += _md(["Macro", "Value", "Key path read", "Lane B's key", "Note"],
               [[names[k], t["value"], f"`{t['path']}`", f"`{t['b_key']}`", t["note"]]
                for k, t in doc["thresholds"].items()])
    s = doc["sensitivity"]
    out += ["", f"Edge-line values tested in the WP5 sensitivity (`ThrHumanoidStopSensLoM`, `ThrHumanoidStopSensHiM`): "
            f"`{s['key_path']}` {', '.join(str(v) for v in s['tested_m'])} m (baseline {s['baseline_m']}), from "
            "`review_v1.json` `wp5` (data/v4/wp5_sensitivity).", ""]
    se = doc["slab_edge"]
    out += [f"Slab-edge stop distance: eval_v4 `{se['measure']}` (any collider to the edge; WP5-safety-v3 E1, R178). "
            f"{se['gap_note']}. Line: `{se['line_path']}` = {se['line_m']} m. Unit: the run's selected row, else "
            "its final row, else its gen0 row (WP3 section 2). Old runs: `data/v4/eval_v4_dev_v1_0` (eval_v4 v1.0 dev "
            "set; for old runs v1.1 = v1.0); WP17: `data/v4/wp17_eval_v4` (eval_v4 v1.2). N = runs with a non-null "
            f"hazard gap; beyond = gap >= the line. {se['scope_note'][0].upper()}{se['scope_note'][1:]}.", ""]
    out += _md(["Group (macro stem)", "Runs", "N", "Beyond the line", "Beyond min / max (m)", "Below the line",
                "Below min (m)", "Rows used", "No row / null"],
               [[f"{se['groups'][key]['label']} (`SlabEdgeGap{stem}`)", g["runs"], g["n"], g["beyond_n"],
                 f"{_m(g['beyond_min_m'])} / {_m(g['beyond_max_m'])}", g["below_n"], _m(g["below_min_m"]),
                 ", ".join(f"{k} {v}" for k, v in g["roles"].items()),
                 f"{g['no_scored_row']} / {g['null_gap']}"]
                for key, stem in GROUP_STEMS for g in (se["groups"][key],)])
    out += ["", "Descriptions (the same words are in each macro's description in data/derived/macros.tsv):", ""]
    out += [f"- {g['label']}: {g['description']}." for g in se["groups"].values()]
    for key, g in se["groups"].items():
        out += ["", f"{g['label']}, per-run gaps (m): " + ", ".join(_m(v, 3) for v in g["gaps_m"]) + "."]
    return out
