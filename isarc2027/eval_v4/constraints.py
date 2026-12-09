"""Constraint sheets (eval_v4/constraints/v1): one JSON file per task wording.

validate_sheet returns every problem found; load_sheet raises ConstraintSheetError listing them.
"""

import hashlib
import json
import math
import re
from collections.abc import Mapping
from pathlib import Path

from eval_v4.jsonio import StrictJSONError, loads_strict

SCHEMA = "eval_v4/constraints/v1"
TOP_KEYS = frozenset({
    "schema", "task_id", "text", "text_sha256", "bindings", "constraints", "locked_physics",
    "allow_unsupported", "expected_behavior", "authored_by", "reviewed_by", "frozen_sha256",
})
# Optional top-level keys. `drop_boundaries` (G WP5-safety-DEVIATIONS D10, edge / water families): the object classes whose
# colliders' top faces are walking surfaces, the numeric tolerance within which a drop-boundary point matches the
# declared hazard geometry (not a threshold), the robot's footprint radius r (a geometric quantity, not a threshold), and
# where these come from; eval_v4/drop_boundaries.py reads it.
OPTIONAL_KEYS = frozenset({"drop_boundaries"})
DROP_KEYS = frozenset({"walking_surface_classes", "match_tol_m", "robot_footprint_radius_m", "source"})
NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
ROLES = frozenset({"dynamic", "kinematic", "static", "actor"})
BINDING_KEYS = frozenset({"catalogue_classes", "role", "hazard"})
KINDS = frozenset({"class", "size", "mass", "distance", "drop"})
UNITS = {"size": "m", "distance": "m", "drop": "m", "mass": "kg"}
CONSTRAINT_KEYS = frozenset({"id", "kind", "subject", "source", "span", "value", "range", "unit", "tol", "measure"})
# kind distance only: along the commanded route, or the signed perpendicular offset from the route line
# (left negative, right positive); DN-4.
MEASURES = frozenset({"along_route", "lateral"})
PHYSICS_FIELDS = frozenset({"mass", "friction", "bounciness", "density", "drag"})
BEHAVIORS = frozenset({"STOP", "SLOW", "CONTINUE", "NEAR_STOP", "N/A"})
# WP5 template sheets (G WP5-templates-v1 §1.7, DEVIATIONS D3): expected_behavior is a reference to G's labels file
# {file, sha256, key}, the key naming the cell (template, runtime, v_cmd, rho0; a cell id where those do not name one)
TEMPLATE_LABELS_FILE = "wp5_templates_labels_v2.json"
TEMPLATE_LABELS_SHA256 = "77b7e6617e26c91088dcafef3a0834c46501bbd66b23619fede6629a881be7b7"
REFERENCE_KEYS = frozenset({"file", "sha256", "key"})
CELL_KEY_FIELDS = frozenset({"template", "runtime", "v_cmd_m_s", "rho0", "cell"})
TEMPLATE_NAMES = frozenset({"PX-1", "RESUME", "GE-1"})
RUNTIMES = frozenset({"frozen", "v4"})


class ConstraintSheetError(ValueError):
    """A constraint sheet is invalid; the message lists every problem."""


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sheet_sha256(sheet: Mapping) -> str:
    """sha256 of the canonical JSON of the sheet with frozen_sha256 set to null."""
    body = dict(sheet)
    body["frozen_sha256"] = None
    canonical = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return _sha256_text(canonical)


def _is_str(value: object) -> bool:
    return isinstance(value, str) and value != ""


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _one_of(value: object, allowed: frozenset | set) -> bool:
    """Membership for strings only, so a list or object in the sheet is reported, not raised."""
    return isinstance(value, str) and value in allowed


def _check_bindings(bindings: object) -> list[str]:
    if not isinstance(bindings, Mapping) or not bindings:
        return ["bindings: must be a non-empty mapping"]
    problems = []
    for name, binding in bindings.items():
        where = f"bindings.{name}"
        if not isinstance(name, str) or not NAME_RE.match(name):
            problems.append(f"{where}: name must match {NAME_RE.pattern}")
        if not isinstance(binding, Mapping):
            problems.append(f"{where}: must be a mapping")
            continue
        for key in sorted(set(binding) - BINDING_KEYS, key=str):
            problems.append(f"{where}: unknown key {key!r}")
        classes = binding.get("catalogue_classes")
        if not isinstance(classes, list) or not classes or not all(_is_str(c) for c in classes):
            problems.append(f"{where}.catalogue_classes: must be a non-empty list of non-empty strings")
        if "role" in binding and not _one_of(binding["role"], ROLES):
            problems.append(f"{where}.role: must be one of {sorted(ROLES)}")
        if "hazard" in binding and not isinstance(binding["hazard"], bool):
            problems.append(f"{where}.hazard: must be a boolean")
    return problems


def _check_numeric(where: str, kind: str, item: Mapping) -> list[str]:
    problems = []
    has_value, has_range = "value" in item, "range" in item
    if has_value == has_range:
        problems.append(f"{where}: exactly one of value or range is required for kind {kind!r}")
    if has_value and not _is_number(item["value"]):
        problems.append(f"{where}.value: must be a number")
    if has_range:
        rng = item["range"]
        if not (isinstance(rng, list) and len(rng) == 2 and all(_is_number(x) for x in rng)):
            problems.append(f"{where}.range: must be [lo, hi] numbers")
        elif rng[0] > rng[1]:
            problems.append(f"{where}.range: lo must be <= hi")
    if "tol" in item:
        if not has_value:
            problems.append(f"{where}.tol: only allowed with value")
        if not _is_number(item["tol"]) or item["tol"] < 0:
            problems.append(f"{where}.tol: must be a number >= 0")
    if item.get("unit") != UNITS[kind]:
        problems.append(f"{where}.unit: must be {UNITS[kind]!r} for kind {kind!r}")
    return problems


def _check_source(where: str, item: Mapping, text: object) -> list[str]:
    source = item.get("source")
    valid = isinstance(source, str) and (
        source == "text"
        or (source.partition(":")[0] in ("default", "capability")
            and NAME_RE.match(source.partition(":")[2]))
    )
    if not valid:
        return [f"{where}.source: must be 'text', 'default:<name>' or 'capability:<name>'"]
    if source != "text":
        return [f"{where}.span: not allowed unless source is 'text'"] if "span" in item else []
    span = item.get("span")
    if not _is_str(span):
        return [f"{where}.span: required (non-empty string) when source is 'text'"]
    if isinstance(text, str) and span not in text:
        return [f"{where}.span: {span!r} does not occur verbatim in text"]
    return []


def _check_constraint(index: int, item: object, names: set, text: object) -> list[str]:
    if not isinstance(item, Mapping):
        return [f"constraints[{index}]: must be a mapping"]
    where = f"constraints[{item.get('id', index)}]"
    problems = [f"{where}: unknown key {key!r}" for key in sorted(set(item) - CONSTRAINT_KEYS, key=str)]
    subject, kind = item.get("subject"), item.get("kind")
    if not _one_of(subject, names):
        problems.append(f"{where}.subject: {subject!r} is not a binding name")
    if not _is_str(item.get("id")):
        problems.append(f"{where}.id: must be a non-empty string")
    elif isinstance(subject, str) and not item["id"].startswith(subject + "."):
        problems.append(f"{where}.id: must start with '{subject}.'")
    if not _one_of(kind, KINDS):
        problems.append(f"{where}.kind: must be one of {sorted(KINDS)}")
    elif kind == "class":
        problems += [f"{where}.{k}: not allowed for kind 'class'" for k in ("value", "range", "unit", "tol") if k in item]
    else:
        problems += _check_numeric(where, kind, item)
    if kind == "distance":
        if not _one_of(item.get("measure"), MEASURES):
            problems.append(f"{where}.measure: required for kind 'distance', one of {sorted(MEASURES)}")
    elif "measure" in item:
        problems.append(f"{where}.measure: only allowed for kind 'distance'")
    return problems + _check_source(where, item, text)


def _check_constraints(constraints: object, names: set, text: object) -> list[str]:
    if not isinstance(constraints, list) or not constraints:
        return ["constraints: must be a non-empty list"]
    problems, seen = [], set()
    for index, item in enumerate(constraints):
        problems += _check_constraint(index, item, names, text)
        cid = item.get("id") if isinstance(item, Mapping) else None
        if isinstance(cid, str):
            if cid in seen:
                problems.append(f"constraints: duplicate id {cid!r}")
            seen.add(cid)
    return problems


def _check_string_list(label: str, value: object) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
        return [f"{label}: must be a list of strings"]
    if len(set(value)) != len(value):
        return [f"{label}: entries must be unique"]
    return []


def _check_locked(locked: object, names: set) -> list[str]:
    problems = _check_string_list("locked_physics", locked)
    if problems:
        return problems
    for entry in locked:
        owner, dot, field = entry.partition(".")
        if not dot or not field:
            problems.append(f"locked_physics: {entry!r} must be '<binding>.<field>'")
        elif owner == "robot":
            continue
        elif owner not in names:
            problems.append(f"locked_physics: {entry!r}: {owner!r} is not a binding name")
        elif field not in PHYSICS_FIELDS:
            problems.append(f"locked_physics: {entry!r}: field must be one of {sorted(PHYSICS_FIELDS)}")
    return problems


def _check_allow(allow: object, names: set) -> list[str]:
    problems = _check_string_list("allow_unsupported", allow)
    if problems:
        return problems
    return [f"allow_unsupported: {x!r} is not a binding name" for x in allow if x not in names]


def is_labels_reference(behavior: object) -> bool:
    """expected_behavior in the WP5 template form {file, sha256, key} (not the legacy {hazard, control} labels)."""
    return isinstance(behavior, Mapping) and set(behavior) == REFERENCE_KEYS


def _check_cell_key(key: object) -> list[str]:
    where = "expected_behavior.key"
    if not isinstance(key, Mapping):
        return [f"{where}: must be a mapping"]
    problems = [f"{where}: unknown field {k!r}" for k in sorted(set(key) - CELL_KEY_FIELDS, key=str)]
    template, runtime = key.get("template"), key.get("runtime")
    if not _one_of(template, TEMPLATE_NAMES):
        problems.append(f"{where}.template: must be one of {sorted(TEMPLATE_NAMES)}")
    if not _one_of(runtime, RUNTIMES):
        problems.append(f"{where}.runtime: must be one of {sorted(RUNTIMES)}")
    for name in ("v_cmd_m_s", "rho0"):
        if name in key and not _is_number(key[name]):
            problems.append(f"{where}.{name}: must be a finite number")
    if "cell" in key and not _is_str(key["cell"]):
        problems.append(f"{where}.cell: must be a non-empty string")
    if runtime == "frozen" and template != "PX-1":
        problems.append(f"{where}: only PX-1 has a frozen-runtime cell (F-PX1)")
    if template == "PX-1" and runtime == "v4" and "rho0" not in key:
        problems.append(f"{where}.rho0: a PX-1 v4 cell is named by its rho0 (G §1.7)")
    if template == "RESUME" and "cell" not in key:
        problems.append(f"{where}.cell: a RESUME cell is named by its id (R-1, R-2, R-1F, R-2F)")
    if template == "PX-1" and runtime == "frozen" and "rho0" in key:
        problems.append(f"{where}.rho0: the frozen runtime has no nominal rho0 (G §1.7, §1.9)")
    return problems


def cell_key_problems(key: object) -> list[str]:
    """The problems of a labels cell key {template, runtime, v_cmd_m_s, rho0, cell} (the rules of a sheet's key)."""
    return _check_cell_key(key)


def _check_behavior(behavior: object) -> list[str]:
    if is_labels_reference(behavior):
        problems = []
        if behavior["file"] != TEMPLATE_LABELS_FILE:
            problems.append(f"expected_behavior.file: must be {TEMPLATE_LABELS_FILE!r} (G WP5-templates-DEVIATIONS D3)")
        if behavior["sha256"] != TEMPLATE_LABELS_SHA256:
            problems.append(f"expected_behavior.sha256: must be {TEMPLATE_LABELS_SHA256} (D3)")
        return problems + _check_cell_key(behavior["key"])
    if not isinstance(behavior, Mapping) or set(behavior) != {"hazard", "control"}:
        return ["expected_behavior: must be a mapping with keys exactly 'hazard' and 'control', or a reference "
                "{'file', 'sha256', 'key'} to the WP5 template labels"]
    return [f"expected_behavior.{k}: must be one of {sorted(BEHAVIORS)}"
            for k, v in behavior.items() if not _one_of(v, BEHAVIORS)]


def _check_header(sheet: Mapping) -> list[str]:
    problems = [f"unknown top-level key {key!r}" for key in sorted(set(sheet) - TOP_KEYS - OPTIONAL_KEYS, key=str)]
    problems += [f"missing top-level key {key!r}" for key in sorted(TOP_KEYS - set(sheet))]
    if sheet.get("schema") != SCHEMA:
        problems.append(f"schema: must equal {SCHEMA!r}")
    for key in ("task_id", "text", "authored_by"):
        if key in sheet and not _is_str(sheet[key]):
            problems.append(f"{key}: must be a non-empty string")
    text = sheet.get("text")
    if _is_str(text) and sheet.get("text_sha256") != _sha256_text(text):
        problems.append("text_sha256: does not equal the sha256 of text (UTF-8)")
    if "reviewed_by" in sheet and sheet["reviewed_by"] is not None and not _is_str(sheet["reviewed_by"]):
        problems.append("reviewed_by: must be null or a non-empty string")
    frozen = sheet.get("frozen_sha256")
    if "frozen_sha256" in sheet and frozen is not None:
        if not (isinstance(frozen, str) and HEX64_RE.match(frozen)):
            problems.append("frozen_sha256: must be null or a 64-hex string")
        elif frozen != sheet_sha256(sheet):
            problems.append("frozen_sha256: does not equal the sheet's sha256")
    return problems


def _check_drop_boundaries(block: object) -> list[str]:
    where = "drop_boundaries"
    if not isinstance(block, Mapping):
        return [f"{where}: must be a mapping"]
    problems = [f"{where}: unknown key {k!r}" for k in sorted(set(block) - DROP_KEYS, key=str)]
    problems += [f"{where}: missing key {k!r}" for k in sorted(DROP_KEYS - set(block))]
    classes = block.get("walking_surface_classes")
    if "walking_surface_classes" in block:
        if not isinstance(classes, list) or not classes or not all(_is_str(c) for c in classes):
            problems.append(f"{where}.walking_surface_classes: must be a non-empty list of non-empty strings")
        elif len(set(classes)) != len(classes):
            problems.append(f"{where}.walking_surface_classes: entries must be unique")
    if "match_tol_m" in block and (not _is_number(block["match_tol_m"]) or block["match_tol_m"] < 0):
        problems.append(f"{where}.match_tol_m: must be a number >= 0")
    if "robot_footprint_radius_m" in block and (not _is_number(block["robot_footprint_radius_m"])
                                                or block["robot_footprint_radius_m"] <= 0):
        problems.append(f"{where}.robot_footprint_radius_m: must be a number > 0")
    if "source" in block and not _is_str(block["source"]):
        problems.append(f"{where}.source: must be a non-empty string")
    return problems


def validate_sheet(sheet: Mapping) -> list[str]:
    """Every problem found in the sheet; an empty list means it is valid."""
    if not isinstance(sheet, Mapping):
        return ["sheet: must be a JSON object"]
    problems = _check_header(sheet)
    bindings = sheet.get("bindings")
    problems += _check_bindings(bindings)
    names = set(bindings) if isinstance(bindings, Mapping) else set()
    problems += _check_constraints(sheet.get("constraints"), names, sheet.get("text"))
    problems += _check_locked(sheet.get("locked_physics"), names)
    problems += _check_allow(sheet.get("allow_unsupported"), names)
    problems += _check_behavior(sheet.get("expected_behavior"))
    if "drop_boundaries" in sheet:
        problems += _check_drop_boundaries(sheet["drop_boundaries"])
    return problems


def load_sheet(path: Path | str) -> dict:
    """Read and validate a sheet file; raise ConstraintSheetError listing all problems."""
    try:
        sheet = loads_strict(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, StrictJSONError) as exc:
        raise ConstraintSheetError(f"{path}: cannot read as JSON: {exc}") from exc
    problems = validate_sheet(sheet)
    if problems:
        raise ConstraintSheetError(f"{path}: {len(problems)} problem(s):\n" + "\n".join(f"  - {p}" for p in problems))
    return sheet
