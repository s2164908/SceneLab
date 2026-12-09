"""Loaders for eval_v4's own data files: constraint sheets by task id, the default dimensions, robot capability
cards and the legacy geometry tables.

Every loader reads the file's bytes once, parses them strictly (no duplicate keys, no NaN) and returns the data
with the sha256 of those bytes, so an output can name the exact input it used. A sheet is also validated
(`eval_v4.constraints.validate_sheet`), checked against its file name, against `SHA256SUMS` when that file exists,
and against the defaults file for every `default:<name>` source (same range, same unit).

Files (all under the package directory):
  constraints/<task_id>.json, constraints/SHA256SUMS   one sheet per task wording; sums written at freezing
  constraints/pair_notes.json                          condition-flip pairs and task notes (safety_params.py)
  defaults/dimensions.json                             schema eval_v4/defaults/v1
  defaults/execution.json                              schema eval_v4/execution_defaults/v1
  robots/<name>.json                                   schema eval_v4/robot_card/v1
  geometry/<name>.json                                 schema eval_v4/legacy_geometry/v1
"""

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from eval_v4.constraints import ConstraintSheetError, validate_sheet
from eval_v4.jsonio import StrictJSONError, loads_strict
from eval_v4.sensitivity import REGISTERED_THRESHOLDS_SHA256

PACKAGE_DIR = Path(__file__).resolve().parent
CONSTRAINTS_DIR = PACKAGE_DIR / "constraints"
DEFAULTS_PATH = PACKAGE_DIR / "defaults" / "dimensions.json"
EXECUTION_DEFAULTS_PATH = PACKAGE_DIR / "defaults" / "execution.json"
ROBOTS_DIR = PACKAGE_DIR / "robots"
GEOMETRY_DIR = PACKAGE_DIR / "geometry"
SUMS_NAME = "SHA256SUMS"

DEFAULTS_SCHEMA = "eval_v4/defaults/v1"
EXECUTION_DEFAULTS_SCHEMA = "eval_v4/execution_defaults/v1"
ROBOT_CARD_SCHEMA = "eval_v4/robot_card/v1"
GEOMETRY_SCHEMA = "eval_v4/legacy_geometry/v1"
REACH_CHECK = "W2-REACH"

_TASK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_]*$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class DataFileError(ValueError):
    """A data file is missing, unreadable or inconsistent; the message names the file."""


@dataclass(frozen=True)
class LoadedSheet:
    task_id: str
    path: Path
    sha256: str  # of the file's bytes as read
    sheet: Mapping

    @property
    def frozen(self) -> bool:
        return self.sheet.get("frozen_sha256") is not None


def _read_json(path: Path) -> tuple[object, str]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise DataFileError(f"{path}: cannot read: {exc}") from exc
    try:
        data = loads_strict(raw)
    except (json.JSONDecodeError, StrictJSONError, UnicodeDecodeError) as exc:
        raise DataFileError(f"{path}: not valid JSON: {exc}") from exc
    return data, hashlib.sha256(raw).hexdigest()


def _with_sha(path: Path, schema: str) -> dict:
    data, sha = _read_json(path)
    if not isinstance(data, dict) or data.get("schema") != schema:
        raise DataFileError(f"{path}: schema must be {schema!r}")
    if "_sha256" in data:
        raise DataFileError(f"{path}: the key '_sha256' is reserved for the loader")
    data["_sha256"] = sha
    return data


# ---- SHA256SUMS ---------------------------------------------------------------------------------------

def read_sha256sums(path: Path | str) -> dict[str, str]:
    """`<sha256>  <file name>` per line (sha256sum format); blank lines ignored; a duplicate name is an error."""
    path = Path(path)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise DataFileError(f"{path}: cannot read: {exc}") from exc
    sums: dict[str, str] = {}
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        sha, sep, name = line.partition("  ")
        name = name.removeprefix("*")
        if not sep or not _HEX64_RE.match(sha) or not name or "/" in name:
            raise DataFileError(f"{path}:{number}: expected '<sha256>  <file name>'")
        if name in sums:
            raise DataFileError(f"{path}:{number}: {name!r} listed twice")
        sums[name] = sha
    return sums


# ---- constraint sheets --------------------------------------------------------------------------------

def sheet_path(task_id: str, directory: Path | str | None = None) -> Path:
    if not isinstance(task_id, str) or not _TASK_ID_RE.match(task_id):
        raise DataFileError(f"task id {task_id!r} is not a valid sheet name")
    return Path(CONSTRAINTS_DIR if directory is None else directory) / f"{task_id}.json"


def sheet_task_ids(directory: Path | str | None = None) -> list[str]:
    """Task ids of the sheets stored in the directory, sorted. A JSON file whose name is not a task id (such as
    `pair_notes.json`, which has an underscore) is not a sheet."""
    directory = Path(CONSTRAINTS_DIR if directory is None else directory)
    return sorted(p.stem for p in directory.glob("*.json") if _TASK_ID_RE.match(p.stem))


def check_defaults_used(sheet: Mapping, defaults: Mapping) -> list[str]:
    """Problems with the sheet's `default:<name>` constraints: unknown name, or range / unit not the defaults'."""
    problems = []
    table = defaults.get("defaults") or {}
    for item in sheet.get("constraints") or ():
        source = item.get("source") if isinstance(item, Mapping) else None
        if not isinstance(source, str) or not source.startswith("default:"):
            continue
        name = source.partition(":")[2]
        entry = table.get(name)
        if not isinstance(entry, Mapping):
            problems.append(f"constraints[{item.get('id')}]: {source!r} is not in the defaults file")
            continue
        if item.get("range") != entry.get("range") or "value" in item:
            problems.append(f"constraints[{item.get('id')}]: range must equal the default's {entry.get('range')!r}")
        if item.get("unit") != entry.get("unit"):
            problems.append(f"constraints[{item.get('id')}]: unit must equal the default's {entry.get('unit')!r}")
    return problems


def load_sheet_for_task(task_id: str, directory: Path | str | None = None, *, defaults: Mapping | None = None,
                        require_frozen: bool = False) -> LoadedSheet:
    """The sheet of a task wording, validated, with the sha256 of its file.

    `defaults` (a loaded defaults file; the package's own when None) is checked against every default source.
    When the directory holds SHA256SUMS the sheet must be listed there with this sha256. `require_frozen` also
    requires SHA256SUMS, a listing and a set `frozen_sha256`."""
    path = sheet_path(task_id, directory)
    if not path.is_file():
        raise DataFileError(f"no constraint sheet for task {task_id!r} ({path})")
    sheet, sha = _read_json(path)
    problems = validate_sheet(sheet) if isinstance(sheet, Mapping) else ["sheet: must be a JSON object"]
    if not problems and sheet.get("task_id") != task_id:
        problems.append(f"task_id {sheet.get('task_id')!r} does not match the file name {path.name!r}")
    if not problems:
        problems += check_defaults_used(sheet, load_defaults() if defaults is None else defaults)
    if problems:
        raise ConstraintSheetError(f"{path}: {len(problems)} problem(s):\n" + "\n".join(f"  - {p}" for p in problems))
    sums_path = path.parent / SUMS_NAME
    if sums_path.is_file():
        listed = read_sha256sums(sums_path).get(path.name)
        if listed is None:
            raise DataFileError(f"{path}: not listed in {sums_path}")
        if listed != sha:
            raise DataFileError(f"{path}: sha256 {sha} differs from {SUMS_NAME} ({listed})")
    elif require_frozen:
        raise DataFileError(f"{path}: frozen sheet required but {sums_path} does not exist")
    if require_frozen and sheet.get("frozen_sha256") is None:
        raise DataFileError(f"{path}: frozen sheet required but frozen_sha256 is null")
    return LoadedSheet(task_id=task_id, path=path, sha256=sha, sheet=sheet)


def load_item_sheet(item_id: str, directory: Path | str, *, defaults: Mapping | None = None) -> LoadedSheet:
    """The constraint sheet of a WP5 template ITEM (ruling R-F3 (b)): `<directory>/<item_id>.json`, validated like any
    sheet and listed in the directory's SHA256SUMS when it has one. Its `task_id` may be the item id or the base task id
    (template items share the base task id); its expected_behavior must be the labels reference form {file, sha256,
    key}, never the legacy label form."""
    from eval_v4.constraints import is_labels_reference
    path = sheet_path(item_id, directory)
    if not path.is_file():
        raise DataFileError(f"no item constraint sheet for {item_id!r} ({path})")
    sheet, sha = _read_json(path)
    problems = validate_sheet(sheet) if isinstance(sheet, Mapping) else ["sheet: must be a JSON object"]
    if not problems:
        problems += check_defaults_used(sheet, load_defaults() if defaults is None else defaults)
    if not problems and not is_labels_reference(sheet.get("expected_behavior")):
        problems.append("expected_behavior must be the labels reference form {file, sha256, key} for a template item "
                        "(the legacy label form is refused)")
    if problems:
        raise ConstraintSheetError(f"{path}: {len(problems)} problem(s):\n" + "\n".join(f"  - {p}" for p in problems))
    sums_path = path.parent / SUMS_NAME
    if sums_path.is_file():
        listed = read_sha256sums(sums_path).get(path.name)
        if listed != sha:
            raise DataFileError(f"{path}: sha256 {sha} is not listed in {sums_path} ({listed})")
    return LoadedSheet(task_id=item_id, path=path, sha256=sha, sheet=sheet)


# ---- defaults -----------------------------------------------------------------------------------------

def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def load_defaults(path: Path | str | None = None) -> dict:
    """The default-dimension table; each entry has range [lo, hi], unit 'm', kind and source."""
    path = Path(DEFAULTS_PATH if path is None else path)
    data = _with_sha(path, DEFAULTS_SCHEMA)
    registration = data.get("registration")
    if not isinstance(registration, Mapping) or registration.get("sha256") != REGISTERED_THRESHOLDS_SHA256:
        raise DataFileError(f"{path}: registration.sha256 must be the registered thresholds {REGISTERED_THRESHOLDS_SHA256}")
    table = data.get("defaults")
    if not isinstance(table, Mapping) or not table:
        raise DataFileError(f"{path}: 'defaults' must be a non-empty mapping")
    for name, entry in table.items():
        where = f"{path}: defaults.{name}"
        if not isinstance(name, str) or not _NAME_RE.match(name) or not isinstance(entry, Mapping):
            raise DataFileError(f"{where}: bad name or entry")
        rng = entry.get("range")
        if not (isinstance(rng, list) and len(rng) == 2 and all(_is_number(x) for x in rng) and rng[0] <= rng[1]):
            raise DataFileError(f"{where}.range: must be [lo, hi] numbers with lo <= hi")
        if entry.get("unit") != "m":
            raise DataFileError(f"{where}.unit: must be 'm'")
        for key in ("kind", "source"):
            if not isinstance(entry.get(key), str) or not entry[key]:
                raise DataFileError(f"{where}.{key}: must be a non-empty string")
    return data


def default_range(defaults: Mapping, name: str) -> list:
    entry = (defaults.get("defaults") or {}).get(name)
    if not isinstance(entry, Mapping):
        raise DataFileError(f"no default named {name!r}")
    return entry["range"]


# ---- execution defaults ------------------------------------------------------------------------------

def _leaves(node: object, path: str = ""):
    """(dotted path, entry) of every mapping with a `value` key, however deep."""
    if isinstance(node, Mapping):
        if "value" in node:
            yield path, node
        else:
            for key, child in node.items():
                yield from _leaves(child, f"{path}.{key}" if path else str(key))


def load_execution_defaults(path: Path | str | None = None) -> dict:
    """The numbers and part names of the execution layer (`defaults/execution.json`). Every entry (a mapping with a
    `value`) names its `source`; a numeric one also its `unit`. The file must name the registered thresholds' sha256."""
    path = Path(EXECUTION_DEFAULTS_PATH if path is None else path)
    data = _with_sha(path, EXECUTION_DEFAULTS_SCHEMA)
    registration = data.get("registration")
    if not isinstance(registration, Mapping) or registration.get("sha256") != REGISTERED_THRESHOLDS_SHA256:
        raise DataFileError(f"{path}: registration.sha256 must be the registered thresholds {REGISTERED_THRESHOLDS_SHA256}")
    entries = list(_leaves({k: v for k, v in data.items() if k not in ("registration", "design", "_sha256")}))
    if not entries:
        raise DataFileError(f"{path}: no entries")
    for where, entry in entries:
        if not isinstance(entry.get("source"), str) or not entry["source"]:
            raise DataFileError(f"{path}: {where}.source must be a non-empty string")
        if isinstance(entry["value"], (int, float)) and not isinstance(entry["value"], bool):
            if not math.isfinite(entry["value"]) or not isinstance(entry.get("unit"), str) or not entry["unit"]:
                raise DataFileError(f"{path}: {where}: a numeric value must be finite and have a unit")
    return data


def execution_value(defaults: Mapping, dotted: str) -> tuple[object, str]:
    """(value, source text) of one execution default, e.g. `execution_value(d, "placement.speed_max_m_s")`. The
    source text names the file path, the source label and the DESIGN row or wording, for a check's `source`."""
    node: object = defaults
    for key in dotted.split("."):
        if not isinstance(node, Mapping) or key not in node:
            raise DataFileError(f"execution defaults have no entry {dotted!r}")
        node = node[key]
    if not isinstance(node, Mapping) or "value" not in node:
        raise DataFileError(f"execution defaults entry {dotted!r} has no value")
    cite = f"; {node['cite']}" if node.get("cite") else ""
    return node["value"], f"eval_v4/defaults/execution.json:{dotted} ({node['source']}{cite})"


# ---- robot cards --------------------------------------------------------------------------------------

def load_robot_card(name: str = "jackal_arm5", directory: Path | str | None = None) -> dict:
    """A robot capability card. Its W2-REACH block must carry the model, the decision and constants that
    each have a value, a kind and a source; the card must name the registered thresholds sha256."""
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise DataFileError(f"robot card name {name!r} is not valid")
    path = Path(ROBOTS_DIR if directory is None else directory) / f"{name}.json"
    data = _with_sha(path, ROBOT_CARD_SCHEMA)
    if data.get("robot") != name:
        raise DataFileError(f"{path}: robot {data.get('robot')!r} does not match the file name")
    registration = data.get("registration")
    if not isinstance(registration, Mapping) or registration.get("sha256") != REGISTERED_THRESHOLDS_SHA256:
        raise DataFileError(f"{path}: registration.sha256 must be the registered thresholds {REGISTERED_THRESHOLDS_SHA256}")
    reach = data.get(REACH_CHECK)
    if not isinstance(reach, Mapping) or not isinstance(reach.get("model"), Mapping) \
            or not isinstance(reach.get("decision"), str):
        raise DataFileError(f"{path}: {REACH_CHECK} must carry 'model' and 'decision'")
    constants = reach.get("constants")
    if not isinstance(constants, Mapping) or not constants:
        raise DataFileError(f"{path}: {REACH_CHECK}.constants must be a non-empty mapping")
    for cname, const in constants.items():
        if not (isinstance(const, Mapping) and _is_number(const.get("value"))
                and isinstance(const.get("kind"), str) and isinstance(const.get("source"), str)):
            raise DataFileError(f"{path}: {REACH_CHECK}.constants.{cname} needs a numeric value, a kind and a source")
    return data


CARD_BODIES = {"jackal_arm5": ("jackal",)}  # the body ids (catalogue classes) a card describes


def card_mesh_shapes(card: Mapping | None, bodies) -> dict:
    """`geometry` `mesh_extents` for the MeshCollider wheels a robot card sizes: {(body id, part id): {shape: cylinder,
    radius, width, axis, sides, source}} for every body the card covers (its id, without an instance number, is one of
    `CARD_BODIES[card robot]`) and every part id the card lists. Empty when the card gives no radius or width."""
    if not isinstance(card, Mapping):
        return {}
    wheels = card.get("wheel_colliders")
    if not isinstance(wheels, Mapping):
        return {}
    values = {k: (wheels.get(k) or {}).get("value") for k in ("part_ids", "shape", "radius_m", "width_m", "axis",
                                                                 "prism_sides")}
    if values["shape"] != "cylinder" or any(values[k] is None for k in ("part_ids", "radius_m", "width_m", "axis",
                                                                           "prism_sides")):
        return {}
    covers = CARD_BODIES.get(card.get("robot"), ())
    source = (f"eval_v4/robots/{card.get('robot')}.json:wheel_colliders (cylinder r {values['radius_m']} m, width "
              f"{values['width_m']} m, {values['prism_sides']}-sided prism; {wheels['radius_m'].get('kind')})")
    shape = {"shape": "cylinder", "radius": float(values["radius_m"]), "width": float(values["width_m"]),
             "axis": int(values["axis"]), "sides": int(values["prism_sides"]), "source": source}
    out = {}
    for body in bodies:
        if re.sub(r"_\d+$", "", body.id) not in covers:
            continue
        for part in body.parts:
            if part.part_id in values["part_ids"] and part.collider_type == "MeshCollider":
                out[(body.id, part.part_id)] = dict(shape)
    return out


def robot_mesh_shapes(card: Mapping | None, bodies) -> tuple[dict, str | None]:
    """`card_mesh_shapes` with the context's card, or the package's jackal_arm5 card when the runner left the slot empty;
    also the card's sha256 (None when no card could be read)."""
    if card is None:
        try:
            card = load_robot_card()
        except DataFileError:
            return {}, None
    return card_mesh_shapes(card, bodies), card.get("_sha256")


def reach_constant(card: Mapping, name: str) -> float:
    """A W2-REACH constant of a loaded robot card (e.g. 'L_carry_m')."""
    const = card[REACH_CHECK]["constants"].get(name)
    if not isinstance(const, Mapping):
        raise DataFileError(f"robot card {card.get('robot')!r}: no {REACH_CHECK} constant {name!r}")
    return const["value"]


# ---- legacy geometry ----------------------------------------------------------------------------------

def load_legacy_geometry(name: str, directory: Path | str | None = None) -> dict:
    """A legacy geometry table ('legacy_street' or 'legacy_builder')."""
    if not isinstance(name, str) or not _NAME_RE.match(name):
        raise DataFileError(f"geometry table name {name!r} is not valid")
    path = Path(GEOMETRY_DIR if directory is None else directory) / f"{name}.json"
    data = _with_sha(path, GEOMETRY_SCHEMA)
    if data.get("name") != name:
        raise DataFileError(f"{path}: name {data.get('name')!r} does not match the file name")
    source_tree = data.get("source_tree")
    if not isinstance(source_tree, Mapping) or not source_tree.get("commit"):
        raise DataFileError(f"{path}: source_tree.commit is required")
    return data


def street_layout(geometry: Mapping, layout: str) -> Mapping:
    """One road layout ('street_v1' or 'site_road_v1') of the loaded legacy_street table."""
    layouts = geometry.get("layouts") or {}
    if layout not in layouts:
        raise DataFileError(f"legacy street geometry has no layout {layout!r} (has {sorted(layouts)})")
    return layouts[layout]
