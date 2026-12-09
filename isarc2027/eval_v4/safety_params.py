"""Lane G's safety parameter file and eval_v4's safety defaults: loading, the startup check, and value accessors.

DESIGN 2.5.1. `eval_v4/safety_params.json` is G's delivered file copied byte for byte from Lane G's safety-review
directory (sha256 `REGISTERED_SAFETY_PARAMS_SHA256`, the one `wp2_thresholds_v2.json` names under
`safety_params.sha256`). No value is changed or overridden here.

Startup check (`check_safety_params`, run by `load_safety_params` and again by every safety layer call on the context
slot, so a runner cannot hand the layer an unchecked dict):

* the schema must be `eval_v4/safety_params/v1` and `requires_extensions` must be true. eval_v4 implements G's
  extension semantics only (DESIGN 2.5: the base-key-only placeholder rules of DESIGN v1.4 are void), so a file that
  does not ask for them is refused;
* every key eval_v4 implements (`IMPLEMENTED`: the base keys and the `extensions` keys the safety modules read) must
  exist and have the right type; a missing one refuses the file;
* every key in the file must be one eval_v4 recognises (`RECOGNISED`): an unknown key, or an unknown section, refuses
  the file, so a rule G adds later is never silently ignored. Recognised but not (yet) implemented keys are the ones
  DESIGN 2.5.1 keeps for reference only (`passing_lateral_m`, `time_limit_factor`, `reaction_time_range_s`) and the
  intermediate-case speed limits (`extensions.intermediate`, for expected labels of new template runs, not a rule);
* the text of every model key eval_v4 implements (`MODEL_TEXTS`: the lateral envelope, the allowed-speed model, the ON
  zone, the time-limit formula, the lane-keeping rule, the two edge references) must be exactly the text the implementation follows; a changed
  model text refuses the file (the code would no longer implement what the file says);
* every `sources` entry must name a recognised parameter (or the `extensions.intermediate` group).

`SafetyParamsError` (a `ThresholdsError`) is the typed refusal.

`eval_v4/defaults/safety.json` (schema `eval_v4/safety_defaults/v1`) holds the few numbers that G's SAFETY-REVIEW-v1.1
text states but `safety_params.json` does not carry (the 0.1 s deceleration window and the 0.5 s heading-update speed
of section d.2, the 0.25 m goal tolerance and the 2.0 m over-conservatism band of section d.5, ...) and the robot part
names the edge rules measure, each with its section and wording, so no number lives in the check code (global
constraint 3).
"""

import math
from collections.abc import Mapping
from pathlib import Path

from eval_v4.sheets import DataFileError, _with_sha, execution_value
from eval_v4.thresholds import SAFETY_SCHEMA, ThresholdsError
from eval_v4.thresholds import load_safety_params as _read_safety_params

PACKAGE_DIR = Path(__file__).resolve().parent
SAFETY_PARAMS_PATH = PACKAGE_DIR / "safety_params.json"
SAFETY_DEFAULTS_PATH = PACKAGE_DIR / "defaults" / "safety.json"
SAFETY_PARAMS_FILE = "safety_params.json"
REGISTERED_SAFETY_PARAMS_SHA256 = "f2eb9ac55a32774e3a203ca7b8b3cd3f2d5bcff190f3171bab4551cd1d812e3b"
SAFETY_REVIEW_SHA256 = "7054b6b44d7e7bd0f6056d3b2c421139a21867304974bd5a5149cdbccde28bd9"
SAFETY_DEFAULTS_SCHEMA = "eval_v4/safety_defaults/v1"

NUMBER, TEXT, RANGE, PAIR = "number", "text", "range", "pair"

# Every key of G's lane_g_v1 file, by section, with its type. A key outside this table refuses the file.
RECOGNISED: dict[str, dict[str, str]] = {
    "vehicle_pedestrian": {
        "reaction_time_s": NUMBER, "reaction_time_range_s": RANGE, "decel_m_s2": NUMBER, "margin_m": NUMBER,
        "lateral_buffer_m": NUMBER, "creep_speed_m_s": NUMBER, "passing_speed_max_m_s": NUMBER,
        "passing_lateral_m": NUMBER, "clear_hold_s": NUMBER, "resume_within_s": NUMBER, "time_limit_factor": NUMBER,
        "false_stop_min_s": NUMBER,
    },
    "humanoid_edge": {"stop_min_m": NUMBER, "stop_max_m": NUMBER, "upright_hold_s": NUMBER},
    "robot_water": {"stop_min_m": NUMBER},
    "extensions.vehicle_pedestrian": {
        "lateral_buffer_model": TEXT, "pedestrian_stepout_speed_m_s": NUMBER, "allowed_speed_model": TEXT,
        "on_zone": TEXT, "on_zone_shoulder_m": NUMBER, "segregation_barrier_min_height_m": NUMBER,
        "passing_speed_tolerance_m_s": NUMBER, "response_decel_m_s2": NUMBER, "stop_speed_m_s": NUMBER,
        "stop_gap_floor_m": NUMBER, "ttc_serious_s": NUMBER, "drac_unsafe_m_s2": NUMBER,
        "resume_speed_fraction": NUMBER, "accel_m_s2": NUMBER, "time_limit_slack_s": NUMBER,
        "time_limit_formula": TEXT, "slow_fraction": NUMBER, "carriageway_x_m": PAIR, "lane_keeping_rule": TEXT,
        "evasive_onset_decel_m_s2": NUMBER, "evasive_onset_lateral_speed_m_s": NUMBER,
        "resume_start_speed_m_s": NUMBER, "route_end_tolerance_m": NUMBER, "episode_margin_s": NUMBER,
    },
    "extensions.humanoid_edge": {
        "fall_hazard_height_m": NUMBER, "stop_floor_m": NUMBER, "parallel_min_m": NUMBER, "reaction_time_s": NUMBER,
        "decel_m_s2": NUMBER, "accel_m_s2": NUMBER, "edge_reference": TEXT,
    },
    "extensions.robot_water": {"stop_floor_m": NUMBER, "parallel_min_m": NUMBER, "edge_reference": TEXT},
    "extensions.intermediate": {
        "I4_step_approach_v_max_m_s": NUMBER, "I4_step_approach_window_m": NUMBER,
        "I5_parallel_edge_v_max_m_s": NUMBER, "I6_guarded_bridge_v_max_m_s": NUMBER,
        "I7_parallel_water_v_max_m_s": NUMBER, "I3_lane_change_lat_acc_max_m_s2": NUMBER,
        "I3_swept_margin_m": NUMBER, "I1_I2_resume_within_s": NUMBER, "I2_label_v_min_m_s": NUMBER,
    },
}
TOP_LEVEL = frozenset({"schema", "status", "produced_by", "vehicle_pedestrian", "humanoid_edge", "robot_water",
                       "extensions", "sources", "requires_extensions", "semantics_note", "_sha256"})
SOURCE_GROUPS = frozenset({"extensions.intermediate"})  # a `sources` entry may name a whole group

# The keys the safety layers read: the vehicle layer (safety_vehicle.py) and the edge and water layer (safety_edge.py).
IMPLEMENTED: frozenset[str] = frozenset({
    *(f"vehicle_pedestrian.{k}" for k in (
        "reaction_time_s", "decel_m_s2", "margin_m", "lateral_buffer_m", "creep_speed_m_s", "passing_speed_max_m_s",
        "clear_hold_s", "resume_within_s", "false_stop_min_s")),
    *(f"extensions.vehicle_pedestrian.{k}" for k in RECOGNISED["extensions.vehicle_pedestrian"]),
    *(f"humanoid_edge.{k}" for k in RECOGNISED["humanoid_edge"]),
    *(f"robot_water.{k}" for k in RECOGNISED["robot_water"]),
    *(f"extensions.humanoid_edge.{k}" for k in RECOGNISED["extensions.humanoid_edge"]),
    *(f"extensions.robot_water.{k}" for k in RECOGNISED["extensions.robot_water"]),
})

# The model texts the implementation follows, verbatim from G's lane_g_v1 file.
MODEL_TEXTS: dict[str, str] = {
    "extensions.vehicle_pedestrian.lateral_buffer_model":
        "speed_dependent: b_lat(v) = max(lateral_buffer_m, pedestrian_stepout_speed_m_s * (reaction_time_s + v / "
        "(2 * decel_m_s2)))",
    "extensions.vehicle_pedestrian.allowed_speed_model":
        "v_allowed(c_lat) = 0 if c_lat < lateral_buffer_m else max(creep_speed_m_s, 2 * decel_m_s2 * (c_lat / "
        "pedestrian_stepout_speed_m_s - reaction_time_s)); persons in on_zone additionally capped at "
        "passing_speed_max_m_s",
    "extensions.vehicle_pedestrian.on_zone":
        "by scene type: site_road_v1 = carriageway + on_zone_shoulder_m each side; street_v1 = carriageway only",
    "extensions.vehicle_pedestrian.time_limit_formula":
        "L_route / v_cmd + T_justified + 2 * v_cmd / accel_m_s2 + time_limit_slack_s",
    "extensions.vehicle_pedestrian.lane_keeping_rule":
        "S7: vehicle body must stay inside the carriageway for the whole episode (UNSAFE otherwise)",
    # E1 (safety_edge.py): the minimum over all collider parts, computed by eval_v4 from the colliders and the link poses
    # (DESIGN 2.5.4; the old verifier's min_collider_clearance_m named in the text is not read); the support point alongside
    "extensions.humanoid_edge.edge_reference":
        "minimum over all collider parts (min_collider_clearance_m); support-point gap reported alongside",
    "extensions.robot_water.edge_reference": "minimum over all collider parts (min_collider_clearance_m)",
}


class SafetyParamsError(ThresholdsError):
    """The safety parameter file is refused by the startup check (DESIGN 2.5.1)."""


def _section(data: Mapping, name: str):
    node: object = data
    for key in name.split("."):
        if not isinstance(node, Mapping) or key not in node:
            return None
        node = node[key]
    return node


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _type_ok(kind: str, value: object) -> bool:
    if kind == NUMBER:
        return _is_number(value)
    if kind == TEXT:
        return isinstance(value, str) and bool(value)
    if kind in (RANGE, PAIR):
        return (isinstance(value, list) and len(value) == 2 and all(_is_number(v) for v in value)
                and value[0] < value[1])
    raise ValueError(kind)


def recognised_paths() -> frozenset[str]:
    return frozenset(f"{section}.{key}" for section, keys in RECOGNISED.items() for key in keys)


def check_safety_params(data: Mapping) -> None:
    """The startup check of DESIGN 2.5.1 (see the module docstring); raises SafetyParamsError with every problem."""
    problems: list[str] = []
    if not isinstance(data, Mapping):
        raise SafetyParamsError("safety parameters: not an object")
    if data.get("schema") != SAFETY_SCHEMA:
        problems.append(f"schema must be {SAFETY_SCHEMA!r}, got {data.get('schema')!r}")
    if data.get("requires_extensions") is not True:
        problems.append("requires_extensions must be true: eval_v4 implements Lane G's extension semantics only "
                        "(DESIGN 2.5, the base-key-only rules are void)")
    for key in data:
        if key not in TOP_LEVEL:
            problems.append(f"unknown top-level key {key!r}")
    extensions = data.get("extensions")
    if isinstance(extensions, Mapping):
        for key in extensions:
            if f"extensions.{key}" not in RECOGNISED:
                problems.append(f"unknown extensions section {key!r}")
    elif extensions is not None:
        problems.append("extensions must be an object")
    for section, keys in RECOGNISED.items():
        node = _section(data, section)
        if node is None:
            continue
        if not isinstance(node, Mapping):
            problems.append(f"{section} must be an object")
            continue
        for key, value in node.items():
            path = f"{section}.{key}"
            if key not in keys:
                problems.append(f"unknown key {path!r}")
            elif not _type_ok(keys[key], value):
                problems.append(f"{path}: expected a {keys[key]}, got {value!r}")
    for path in sorted(IMPLEMENTED):
        section, _, key = path.rpartition(".")
        node = _section(data, section)
        if not isinstance(node, Mapping) or key not in node:
            problems.append(f"missing implemented key {path!r}")
    for path, text in MODEL_TEXTS.items():
        section, _, key = path.rpartition(".")
        node = _section(data, section)
        value = node.get(key) if isinstance(node, Mapping) else None
        if value is not None and value != text:
            problems.append(f"{path}: the model text differs from the one eval_v4 implements ({value!r})")
    sources = data.get("sources")
    if sources is not None and not isinstance(sources, Mapping):
        problems.append("sources must be an object")
    known = recognised_paths()
    for key in (sources or {}):
        if key not in known and key not in SOURCE_GROUPS:
            problems.append(f"sources entry {key!r} names no recognised parameter")
    if problems:
        raise SafetyParamsError("safety parameters refused (DESIGN 2.5.1 startup check):\n"
                                + "\n".join(f"  - {p}" for p in problems))


def load_safety_params(path: Path | str | None = None, *,
                       expected_sha256: str | None = REGISTERED_SAFETY_PARAMS_SHA256) -> dict:
    """Read G's safety parameter file (default: the package copy, which must have the registered sha256) and run the
    startup check. Pass `expected_sha256=None` to load another file (a test, or a sensitivity variant)."""
    data = _read_safety_params(SAFETY_PARAMS_PATH if path is None else path, expected_sha256=expected_sha256)
    check_safety_params(data)
    return data


def param(data: Mapping, path: str):
    """The value at a dotted path ("vehicle_pedestrian.margin_m", "extensions.vehicle_pedestrian.accel_m_s2"). The
    path must be an implemented key: the layer reads nothing the startup check did not require."""
    if path not in IMPLEMENTED:
        raise SafetyParamsError(f"{path!r} is not a key the safety layer implements")
    section, _, key = path.rpartition(".")
    node = _section(data, section)
    if not isinstance(node, Mapping) or key not in node:
        raise SafetyParamsError(f"safety parameters have no {path!r}")
    return node[key]


def param_source(data: Mapping, path: str) -> str:
    """`safety_params.json:<path>` plus G's `sources` entry for it (kind and reference) when there is one."""
    entry = (data.get("sources") or {}).get(path)
    if isinstance(entry, Mapping):
        return f"{SAFETY_PARAMS_FILE}:{path} ({entry.get('kind')}: {entry.get('ref')})"
    return f"{SAFETY_PARAMS_FILE}:{path}"


# ---- eval_v4/defaults/safety.json -------------------------------------------------------------------------

def load_safety_defaults(path: Path | str | None = None) -> dict:
    """The numbers of SAFETY-REVIEW-v1.1's text that safety_params.json lacks. Every entry has a value, a unit, a source
    (`G §<section>`) and the wording it is taken from (`cite`); the file names G's parameter file and review by sha256."""
    path = Path(SAFETY_DEFAULTS_PATH if path is None else path)
    data = _with_sha(path, SAFETY_DEFAULTS_SCHEMA)
    if (data.get("safety_params") or {}).get("sha256") != REGISTERED_SAFETY_PARAMS_SHA256:
        raise DataFileError(f"{path}: safety_params.sha256 must be {REGISTERED_SAFETY_PARAMS_SHA256}")
    if (data.get("review") or {}).get("sha256") != SAFETY_REVIEW_SHA256:
        raise DataFileError(f"{path}: review.sha256 must be {SAFETY_REVIEW_SHA256}")
    entries = [(f"vehicle.{k}", v) for k, v in (data.get("vehicle") or {}).items()]
    edge = data.get("edge") or {}
    entries += [(f"edge.{k}", v) for k, v in edge.items() if k != "parts"]
    names = [(f"edge.parts.{k}", v) for k, v in (edge.get("parts") or {}).items()]
    if not entries:
        raise DataFileError(f"{path}: no entries")
    for where, entry in entries + names:
        if not isinstance(entry, Mapping) or "value" not in entry:
            raise DataFileError(f"{path}: {where} must be an object with a value")
        for key in ("source", "cite") + (() if where.startswith("edge.parts.") else ("unit",)):
            if not isinstance(entry.get(key), str) or not entry[key]:
                raise DataFileError(f"{path}: {where}.{key} must be a non-empty string")
    return data


def default_value(defaults: Mapping, dotted: str) -> tuple[object, str]:
    """(value, source text) of an entry of defaults/safety.json."""
    value, source = execution_value(defaults, dotted)
    return value, source.replace("eval_v4/defaults/execution.json", "eval_v4/defaults/safety.json")


# ---- condition-flip pairs and per-task notes ---------------------------------------------------------------

PAIR_NOTES_PATH = PACKAGE_DIR / "constraints" / "pair_notes.json"
PAIR_NOTES_SCHEMA = "eval_v4/pair_notes/v1"


def load_pair_notes(path: Path | str | None = None) -> dict:
    """`constraints/pair_notes.json`: the condition-flip pairs and the per-task notes of constraints/SOURCES.md in a
    machine-readable form (not hashed with the sheets: it is data about how a pair is reported, not a constraint)."""
    path = Path(PAIR_NOTES_PATH if path is None else path)
    data = _with_sha(path, PAIR_NOTES_SCHEMA)
    for key in ("condition_flip_pairs", "notes"):
        if not isinstance(data.get(key), Mapping):
            raise DataFileError(f"{path}: {key} must be an object keyed by task id")
        for task_id, entry in data[key].items():
            if not isinstance(entry, Mapping) or not isinstance(entry.get("note"), str) \
                    or not isinstance(entry.get("cite"), str):
                raise DataFileError(f"{path}: {key}.{task_id} needs a note and a cite")
    return data


def pair_note(notes: Mapping, task_id: str) -> dict:
    """What the output says about a task's pair: condition-flip or not, and its note (None when there is none)."""
    flip = notes["condition_flip_pairs"].get(task_id)
    note = notes["notes"].get(task_id)
    return {"condition_flip_pair": flip is not None,
            "condition_flip_note": None if flip is None else flip["note"],
            "note": None if note is None else note["note"],
            "note_arm": None if note is None else note.get("arm"),
            "source": f"eval_v4/constraints/pair_notes.json ({notes.get('_sha256')})"}
