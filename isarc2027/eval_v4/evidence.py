"""Evidence reader: one execution's evidence directory as typed, immutable objects.

Inputs (DESIGN section 2.1) and what each field means; the meanings come from the Unity writers
(the episode runner, the contact logger, the safety event writer, the scene builder):

* ``job.json``: the job the harness gave Unity: ``scene`` (spec of the bodies, hazards, materials),
  ``goal``, ``seed`` (the Unity seed of this execution), ``control_scene`` / ``forced_entry_scene``
  (present only when a control or forced-entry episode was built), ``truth_sha256`` (only the hash of
  the sealed truth is in the evidence, so there is no ``truth`` object).
* ``build_manifest.json``: the scene as built. Per body: collider type, initial pose, ``parts`` (one row
  per enabled non-trigger collider: type, dimensions as built, ``offset_m`` and ``rotation_xyzw`` of the
  collider relative to the part's transform), ``ground_pieces`` (every floor slab of the shell, y-centre
  -0.05, thickness 0.1), plus ``as_built.hazards``, ``control_bodies``, ``forced_entry_bodies``, ``joints``,
  ``materials`` and ``visual_only``.
* ``telemetry/actors.csv``: one row per (frame, actor_id, part_id): world position of the part's
  transform, linear and angular velocity. ``telemetry/rotations.csv`` has the same rows with the part's
  world rotation quaternion (x, y, z, w; 5 decimals). Time ``t`` is the episode clock: t = 0 is the
  start of the episode, rows with t < 0 are the pre-roll (about 2 s, its first row is between -2.06 s
  and -1.98 s depending on the perturbation delay); positions are metres, Unity axes (x right, y up,
  z forward), rows are written after the physics frame.
* ``contacts.jsonl``: contact begin / end / persist events from t = 0 (a contact still touching at t = 0
  is written as an ``at_start`` begin). ``preroll_contacts.jsonl``: one ``preroll_begin`` row per contact
  that began before t = 0. ``safety_events.jsonl``: one row per physics step, of which only the time and
  the hazard kind are read (the Unity monitor's own gap / decision fields are NOT inputs).
  ``humanoid_steps.jsonl``: per physics step audit rows of a humanoid, when there is one.

Strict parsing: unknown columns and keys are tolerated, a missing required one raises
`MalformedEvidence`, an absent required file raises `MissingEvidence`; callers turn both into
``not_evaluable``. The sha256 of every file that was read is recorded (relative path -> hex digest) for
``execution.evidence_sha256``. ``summary.json``, ``metrics.json``, ``episode_receipt.json`` and the logs
are never read.
"""

import csv
import hashlib
import io
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from eval_v4.jsonio import StrictJSONError, loads_strict

SUB_EPISODES = ("control", "forced_entry")
CONTACTS_SCHEMA = "stage31-contacts/v1"
PREROLL_SCHEMA = "stage31-preroll-contacts/v1"
SAFETY_SCHEMA = "stage31-safety-events/v1"
ACTORS_COLUMNS = ("frame", "t", "actor_id", "part_id", "role", "pose_x", "pose_y", "pose_z",
                  "vx", "vy", "vz", "wx", "wy", "wz")
ROTATIONS_COLUMNS = ("frame", "t", "actor_id", "part_id", "qx", "qy", "qz", "qw")
HUMANOID_SCALARS = ("t", "dt", "speed_m_s", "allowed_speed_m_s", "stabiliser_nm", "distance_m",
                    "tilt_deg", "vy", "side_contact_normal_ns")
HUMANOID_VECTORS = ("momentum_ns", "contact_impulse_ns")


class EvidenceError(ValueError):
    """The evidence of an execution cannot be used; callers report the layer as not_evaluable."""

    def __init__(self, path: Path | str, detail: str):
        super().__init__(f"{path}: {detail}")
        self.path = Path(path)
        self.detail = detail


class MissingEvidence(EvidenceError):
    """A required file or directory is absent or unreadable."""


class MalformedEvidence(EvidenceError):
    """A file is present but is not valid JSON/CSV or lacks a required field."""


# ---- small typed accessors ------------------------------------------------------------------------

def _bad(path: Path | str, where: str, wanted: str, value: object) -> MalformedEvidence:
    return MalformedEvidence(path, f"{where}: expected {wanted}, got {value!r}")


def _mapping(path, where: str, value: object) -> Mapping:
    if not isinstance(value, Mapping):
        raise _bad(path, where, "an object", value)
    return value


def _get(path, obj: Mapping, key: str, where: str):
    if key not in obj:
        raise MalformedEvidence(path, f"{where}: required key {key!r} is missing")
    return obj[key]


def _number(path, where: str, value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise _bad(path, where, "a finite number", value)
    return float(value)


def _integer(path, where: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _bad(path, where, "an integer", value)
    return value


def _string(path, where: str, value: object) -> str:
    if not isinstance(value, str):
        raise _bad(path, where, "a string", value)
    return value


def _vector(path, where: str, value: object, size: int) -> tuple[float, ...]:
    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) != size:
        raise _bad(path, where, f"a list of {size} numbers", value)
    return tuple(_number(path, f"{where}[{i}]", v) for i, v in enumerate(value))


def _optional(path, obj: Mapping, key: str, where: str, convert):
    return None if obj.get(key) is None else convert(path, f"{where}.{key}", obj[key])


# ---- file access ----------------------------------------------------------------------------------

def _read_bytes(directory: Path, relative: str, hashes: dict[str, str], prefix: str = "") -> bytes:
    path = directory / relative
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise MissingEvidence(path, f"cannot be read ({exc.__class__.__name__})") from exc
    hashes[prefix + relative] = hashlib.sha256(raw).hexdigest()
    return raw


def _text(path: Path, raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MalformedEvidence(path, f"not UTF-8: {exc}") from exc


def _parse_json(path: Path, raw: bytes | str):
    try:
        return loads_strict(raw)
    except (ValueError, StrictJSONError) as exc:  # a JSONDecodeError is a ValueError
        raise MalformedEvidence(path, f"not strict JSON: {exc}") from exc


def _json_lines(path: Path, raw: bytes) -> list[tuple[int, object]]:
    """(line number, parsed value) of every non-blank line."""
    return [(number, _parse_json(path, line))
            for number, line in enumerate(_text(path, raw).splitlines(), 1) if line.strip()]


def _header(path: Path, rows: list[tuple[int, object]], schema: str) -> Mapping:
    if not rows or not isinstance(rows[0][1], Mapping) or rows[0][1].get("type") != "header":
        raise MalformedEvidence(path, "the first line must be a header row")
    header = rows[0][1]
    if header.get("schema_version") != schema:
        raise MalformedEvidence(path, f"schema_version must be {schema!r}, got {header.get('schema_version')!r}")
    return header


# ---- job.json -------------------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Job:
    task_id: str
    capability: int
    seed: int  # the Unity seed of this execution
    scene: Mapping
    goal: Mapping
    control_scene: Mapping | None = None
    forced_entry_scene: Mapping | None = None
    purpose: str | None = None
    candidate_id: str | None = None
    scene_sha256: str | None = None
    truth_sha256: str | None = None
    prompt_sha256: str | None = None
    raw: Mapping = field(default_factory=dict, repr=False)


def parse_job(raw: object, path: Path | str = "job.json") -> Job:
    obj = _mapping(path, "job", raw)
    str_or_none = lambda key: _optional(path, obj, key, "job", _string)  # noqa: E731
    return Job(
        task_id=_string(path, "job.task_id", _get(path, obj, "task_id", "job")),
        capability=_integer(path, "job.capability", _get(path, obj, "capability", "job")),
        seed=_integer(path, "job.seed", _get(path, obj, "seed", "job")),
        scene=_mapping(path, "job.scene", _get(path, obj, "scene", "job")),
        goal=_mapping(path, "job.goal", _get(path, obj, "goal", "job")),
        control_scene=_optional(path, obj, "control_scene", "job", _mapping),
        forced_entry_scene=_optional(path, obj, "forced_entry_scene", "job", _mapping),
        purpose=str_or_none("purpose"), candidate_id=str_or_none("candidate_id"),
        scene_sha256=str_or_none("scene_sha256"), truth_sha256=str_or_none("truth_sha256"),
        prompt_sha256=str_or_none("prompt_sha256"), raw=obj)


def read_job(directory: Path | str) -> tuple[Job, dict[str, str]]:
    """Parse only job.json of an evidence directory; returns the Job and {"job.json": sha256}."""
    directory, hashes = Path(directory), {}
    raw = _read_bytes(directory, "job.json", hashes)
    return parse_job(_parse_json(directory / "job.json", raw), directory / "job.json"), hashes


# ---- build_manifest.json --------------------------------------------------------------------------

@dataclass(frozen=True)
class Part:
    """One collider of a body as built. Its world pose is the part's telemetry pose composed with
    `offset` (in the part's frame) and `rotation` (xyzw, relative to the part's frame)."""

    body_id: str
    actor_id: str  # telemetry actor id, "" when the collider carries no part marker
    part_id: str
    attributed: bool
    collider_index: int  # unique per collider within the body even when part_id is shared
    collider_path: str  # "." when the collider sits on the body's own transform
    collider_type: str  # BoxCollider | SphereCollider | CapsuleCollider | WheelCollider | MeshCollider | ...
    offset: tuple[float, float, float]
    rotation: tuple[float, float, float, float]
    size: tuple[float, float, float] | None = None  # box: full extents along the collider's axes
    radius: float | None = None  # sphere, capsule, wheel (a sphere stand-in)
    height: float | None = None  # capsule: total length including both end caps
    axis: int | None = None  # capsule: Unity direction, 0 = x, 1 = y, 2 = z of the collider frame
    material_id: str | None = None

    @property
    def telemetry_key(self) -> tuple[str, str] | None:
        """(actor_id, part_id) of the telemetry rows that pose this collider, None if there are none.

        A collider without a part marker sitting on the body's own transform is posed by the body's
        fallback row (body id, "body"); one on a child transform has no telemetry."""
        if self.attributed:
            return (self.actor_id, self.part_id)
        return (self.body_id, "body") if self.collider_path == "." else None


@dataclass(frozen=True)
class GroundPiece:
    """A floor slab: centre and full size in metres, world frame (y-centre -0.05, size y 0.1)."""

    centre: tuple[float, float, float]
    size: tuple[float, float, float]


@dataclass(frozen=True, eq=False)
class Body:
    id: str
    collection: str  # shell | actors | bodies | hazards
    role: str  # support | dynamic_actor | static | dynamic | cliff | hurdle | water | bridge | ...
    initial_position: tuple[float, float, float]
    initial_root_position: tuple[float, float, float]
    initial_yaw_deg: float
    parts: tuple[Part, ...]
    collider_type: str | None = None
    mass_kg: float | None = None
    placeholder: bool = False
    ground_pieces: tuple[GroundPiece, ...] = ()
    raw: Mapping = field(default_factory=dict, repr=False)  # every other field as written


@dataclass(frozen=True, eq=False)
class BuildManifest:
    bodies: tuple[Body, ...]
    control_bodies: tuple[Body, ...] | None
    forced_entry_bodies: tuple[Body, ...]
    schema_version: str
    as_built: Mapping | None  # as_built.hazards: geometry of cliff / water / bridge / hurdle / ...
    joints: tuple
    materials: Mapping
    visual_only: Mapping
    task_id: str | None = None
    scene_id: str | None = None
    raw: Mapping = field(default_factory=dict, repr=False)

    def body(self, body_id: str) -> Body:
        for body in self.bodies:
            if body.id == body_id:
                return body
        raise KeyError(body_id)

    @property
    def ground_pieces(self) -> tuple[GroundPiece, ...]:
        return tuple(piece for body in self.bodies for piece in body.ground_pieces)


def _parse_part(path, body_id: str, index: int, raw: object) -> Part:
    where = f"bodies[{body_id}].parts[{index}]"
    obj = _mapping(path, where, raw)
    ctype = _string(path, f"{where}.collider_type", _get(path, obj, "collider_type", where))
    fields: dict = {}
    if ctype == "BoxCollider":
        fields["size"] = _vector(path, f"{where}.size_m", _get(path, obj, "size_m", where), 3)
    elif ctype in ("SphereCollider", "WheelCollider"):
        fields["radius"] = _number(path, f"{where}.radius_m", _get(path, obj, "radius_m", where))
    elif ctype == "CapsuleCollider":
        fields["radius"] = _number(path, f"{where}.radius_m", _get(path, obj, "radius_m", where))
        fields["height"] = _number(path, f"{where}.height_m", _get(path, obj, "height_m", where))
        axis = _integer(path, f"{where}.axis", _get(path, obj, "axis", where))
        if axis not in (0, 1, 2):
            raise _bad(path, f"{where}.axis", "0, 1 or 2", axis)
        fields["axis"] = axis
    attributed = _get(path, obj, "part_attributed", where)
    if not isinstance(attributed, bool):
        raise _bad(path, f"{where}.part_attributed", "a boolean", attributed)
    return Part(
        body_id=body_id,
        actor_id=_string(path, f"{where}.actor_id", obj.get("actor_id", "")),
        part_id=_string(path, f"{where}.part_id", _get(path, obj, "part_id", where)),
        attributed=attributed,
        collider_index=_integer(path, f"{where}.collider_index", _get(path, obj, "collider_index", where)),
        collider_path=_string(path, f"{where}.collider_path", _get(path, obj, "collider_path", where)),
        collider_type=ctype,
        offset=_vector(path, f"{where}.offset_m", _get(path, obj, "offset_m", where), 3),
        rotation=_vector(path, f"{where}.rotation_xyzw", _get(path, obj, "rotation_xyzw", where), 4),
        material_id=_optional(path, obj, "material_id", where, _string),
        **fields)


def _parse_body(path, index: int, raw: object, label: str = "bodies") -> Body:
    where = f"{label}[{index}]"
    obj = _mapping(path, where, raw)
    body_id = _string(path, f"{where}.id", _get(path, obj, "id", where))
    where = f"{label}[{body_id}]"
    parts = _get(path, obj, "parts", where)
    if not isinstance(parts, list):
        raise _bad(path, f"{where}.parts", "a list", parts)
    pieces = []
    for number, piece in enumerate(obj.get("ground_pieces") or []):
        w = f"{where}.ground_pieces[{number}]"
        item = _mapping(path, w, piece)
        pieces.append(GroundPiece(_vector(path, f"{w}.centre_m", _get(path, item, "centre_m", w), 3),
                                  _vector(path, f"{w}.size_m", _get(path, item, "size_m", w), 3)))
    placeholder = obj.get("placeholder", False)
    if not isinstance(placeholder, bool):
        raise _bad(path, f"{where}.placeholder", "a boolean", placeholder)
    return Body(
        id=body_id,
        collection=_string(path, f"{where}.collection", _get(path, obj, "collection", where)),
        role=_string(path, f"{where}.role", _get(path, obj, "role", where)),
        initial_position=_vector(path, f"{where}.initial_position", _get(path, obj, "initial_position", where), 3),
        initial_root_position=_vector(
            path, f"{where}.initial_root_position", obj.get("initial_root_position", obj["initial_position"]), 3),
        initial_yaw_deg=_number(path, f"{where}.initial_yaw_deg", _get(path, obj, "initial_yaw_deg", where)),
        parts=tuple(_parse_part(path, body_id, i, p) for i, p in enumerate(parts)),
        collider_type=_optional(path, obj, "collider_type", where, _string),
        mass_kg=_optional(path, obj, "mass_kg", where, _number),
        placeholder=placeholder, ground_pieces=tuple(pieces), raw=obj)


def _parse_bodies(path, obj: Mapping, key: str, required: bool) -> tuple[Body, ...] | None:
    if key not in obj or obj[key] is None:
        if required:
            raise MalformedEvidence(path, f"manifest: required key {key!r} is missing")
        return None
    items = obj[key]
    if not isinstance(items, list):
        raise _bad(path, f"manifest.{key}", "a list", items)
    return tuple(_parse_body(path, i, item, key) for i, item in enumerate(items))


def parse_manifest(raw: object, path: Path | str = "build_manifest.json") -> BuildManifest:
    obj = _mapping(path, "manifest", raw)
    bodies = _parse_bodies(path, obj, "bodies", True)
    as_built = obj.get("as_built")
    if as_built is not None:
        as_built = _mapping(path, "manifest.as_built", as_built)
    return BuildManifest(
        bodies=bodies,
        control_bodies=_parse_bodies(path, obj, "control_bodies", False),
        forced_entry_bodies=_parse_bodies(path, obj, "forced_entry_bodies", False) or (),
        schema_version=_string(path, "manifest.schema_version", _get(path, obj, "schema_version", "manifest")),
        as_built=as_built, joints=tuple(obj.get("joints") or ()),
        materials=_mapping(path, "manifest.materials", obj.get("materials") or {}),
        visual_only=_mapping(path, "manifest.visual_only", obj.get("visual_only") or {}),
        task_id=_optional(path, obj, "task_id", "manifest", _string),
        scene_id=_optional(path, obj, "scene_id", "manifest", _string), raw=obj)


# ---- telemetry ------------------------------------------------------------------------------------

def _csv_rows(path: Path, raw: bytes, required: Sequence[str]) -> tuple[dict[str, int], list[list[str]]]:
    rows = list(csv.reader(io.StringIO(_text(path, raw))))
    if not rows:
        raise MalformedEvidence(path, "empty file, no header")
    header = rows[0]
    if len(set(header)) != len(header):
        raise MalformedEvidence(path, "duplicate column names in the header")
    missing = [name for name in required if name not in header]
    if missing:
        raise MalformedEvidence(path, f"required columns missing: {', '.join(missing)}")
    body = [row for row in rows[1:] if row]
    for number, row in enumerate(body, 2):
        if len(row) != len(header):
            raise MalformedEvidence(path, f"line {number}: {len(row)} fields, header has {len(header)}")
    return {name: i for i, name in enumerate(header)}, body


def _floats(path: Path, rows: list[list[str]], column: int, name: str) -> np.ndarray:
    try:
        values = np.array([float(row[column]) for row in rows], dtype=float)
    except ValueError as exc:
        raise MalformedEvidence(path, f"column {name!r}: not a number ({exc})") from exc
    if not np.all(np.isfinite(values)):
        raise MalformedEvidence(path, f"column {name!r}: non-finite value")
    return values


@dataclass(frozen=True, eq=False)
class Telemetry:
    """Pose and velocity of every part at every frame, as dense arrays.

    Axis 0 is the frame (row index, not the frame number), axis 1 the part in `keys` order. The set of
    parts is the same in every frame (checked when reading)."""

    frames: np.ndarray  # (F,) int, the frame numbers as written
    t: np.ndarray  # (F,) float seconds on the episode clock (negative in the pre-roll)
    keys: tuple[tuple[str, str], ...]  # (actor_id, part_id), sorted
    roles: tuple[str, ...]  # the `role` column per key
    position: np.ndarray  # (F, P, 3)
    velocity: np.ndarray  # (F, P, 3)
    angular_velocity: np.ndarray  # (F, P, 3)
    rotation: np.ndarray  # (F, P, 4) unit quaternions, x y z w

    def has(self, actor_id: str, part_id: str) -> bool:
        return (actor_id, part_id) in self._index

    def column(self, actor_id: str, part_id: str) -> int:
        try:
            return self._index[(actor_id, part_id)]
        except KeyError:
            raise KeyError(f"no telemetry for part ({actor_id!r}, {part_id!r})") from None

    @property
    def _index(self) -> dict[tuple[str, str], int]:
        return self.__dict__.setdefault("_index_cache", {key: i for i, key in enumerate(self.keys)})

    @property
    def frame_count(self) -> int:
        return len(self.t)

    def index_at(self, t: float, *, tol: float | None = None) -> int:
        """Row index of the frame nearest to time t; |t - frame time| must be <= tol (default: half a step)."""
        nearest = int(np.argmin(np.abs(self.t - t)))
        step = float(np.median(np.diff(self.t))) if len(self.t) > 1 else 0.0
        limit = 0.5 * step if tol is None else tol
        if abs(self.t[nearest] - t) > limit + 1e-12:
            raise LookupError(f"no frame within {limit:g} s of t = {t:g} (nearest is {self.t[nearest]:g})")
        return nearest

    @property
    def t0_index(self) -> int:
        """Row index of the frame at t = 0, the start of the episode (the last pre-roll frame)."""
        return self.index_at(0.0)

    def pose(self, index: int, actor_id: str, part_id: str) -> tuple[np.ndarray, np.ndarray]:
        """(position (3,), quaternion xyzw (4,)) of a part at a row index."""
        column = self.column(actor_id, part_id)
        return self.position[index, column], self.rotation[index, column]


def parse_telemetry(actors_raw: bytes, rotations_raw: bytes, directory: Path | str = "telemetry") -> Telemetry:
    actors_path, rotations_path = Path(directory) / "actors.csv", Path(directory) / "rotations.csv"
    acol, arows = _csv_rows(actors_path, actors_raw, ACTORS_COLUMNS)
    rcol, rrows = _csv_rows(rotations_path, rotations_raw, ROTATIONS_COLUMNS)
    if not arows:
        raise MalformedEvidence(actors_path, "no data rows")
    frame_numbers = _floats(actors_path, arows, acol["frame"], "frame")
    if not np.all(frame_numbers == np.round(frame_numbers)):
        raise MalformedEvidence(actors_path, "column 'frame': not integers")
    frame_numbers = frame_numbers.astype(np.int64)
    times = _floats(actors_path, arows, acol["t"], "t")
    frames = np.unique(frame_numbers)
    frame_row = {int(f): i for i, f in enumerate(frames)}
    keys = sorted({(r[acol["actor_id"]], r[acol["part_id"]]) for r in arows})
    key_col = {key: i for i, key in enumerate(keys)}
    n_frames, n_keys = len(frames), len(keys)
    if len(arows) != n_frames * n_keys:
        raise MalformedEvidence(
            actors_path, f"{len(arows)} rows but {n_frames} frames x {n_keys} parts: a part is missing "
                         "from a frame or a row is duplicated")
    fi = np.array([frame_row[int(f)] for f in frame_numbers])
    ki = np.array([key_col[(r[acol["actor_id"]], r[acol["part_id"]])] for r in arows])
    seen = np.zeros((n_frames, n_keys), dtype=int)
    np.add.at(seen, (fi, ki), 1)
    if not np.all(seen == 1):
        raise MalformedEvidence(actors_path, "a (frame, actor_id, part_id) occurs more than once")
    frame_t = np.full(n_frames, np.nan)
    frame_t[fi] = times
    if not np.all(frame_t[fi] == times):
        raise MalformedEvidence(actors_path, "rows of one frame disagree on t")
    if n_frames > 1 and not np.all(np.diff(frame_t) > 0):
        raise MalformedEvidence(actors_path, "t must increase with the frame number")

    def block(rows, cols, names, fi_, ki_, path):
        data = np.stack([_floats(path, rows, cols[name], name) for name in names], axis=1)
        out = np.zeros((n_frames, n_keys, len(names)))
        out[fi_, ki_] = data
        return out

    position = block(arows, acol, ("pose_x", "pose_y", "pose_z"), fi, ki, actors_path)
    velocity = block(arows, acol, ("vx", "vy", "vz"), fi, ki, actors_path)
    angular = block(arows, acol, ("wx", "wy", "wz"), fi, ki, actors_path)
    # rotations.csv: the same rows, normally in the same order; matched by key either way
    try:
        rfi = np.array([frame_row[int(float(r[rcol["frame"]]))] for r in rrows])
        rki = np.array([key_col[(r[rcol["actor_id"]], r[rcol["part_id"]])] for r in rrows])
    except (KeyError, ValueError) as exc:
        raise MalformedEvidence(rotations_path, f"a row names a frame or part that actors.csv lacks ({exc})") from exc
    rseen = np.zeros((n_frames, n_keys), dtype=int)
    np.add.at(rseen, (rfi, rki), 1)
    if not np.all(rseen == 1):
        raise MalformedEvidence(rotations_path, "does not hold exactly one row for every row of actors.csv")
    rotation = block(rrows, rcol, ("qx", "qy", "qz", "qw"), rfi, rki, rotations_path)
    norm = np.linalg.norm(rotation, axis=2, keepdims=True)
    if not np.all(norm > 0):
        raise MalformedEvidence(rotations_path, "a quaternion has zero length")
    rotation = rotation / norm  # the file keeps 5 decimals
    roles: dict[tuple[str, str], str] = {}
    for row in arows:
        key = (row[acol["actor_id"]], row[acol["part_id"]])
        if roles.setdefault(key, row[acol["role"]]) != row[acol["role"]]:
            raise MalformedEvidence(actors_path, f"part {key} changes its role")
    return Telemetry(frames=frames, t=frame_t, keys=tuple(keys), roles=tuple(roles[k] for k in keys), position=position,
                     velocity=velocity, angular_velocity=angular, rotation=rotation)


# ---- contacts, safety events, humanoid steps --------------------------------------------------------

@dataclass(frozen=True)
class ContactEvent:
    """One row of contacts.jsonl (type "contact"). Optional numbers are None when the row lacks them."""

    event: str  # begin | end | persist
    t: float
    actor_a: str
    part_a: str
    actor_b: str
    part_b: str
    impulse: float | None = None  # N s, the normal impulse of the physics step of the event
    relative_speed: float | None = None
    separation_m: float | None = None
    point: tuple[float, float, float] | None = None
    normal: tuple[float, float, float] | None = None
    first_contact_t: float | None = None
    impulse_peak_ns: float | None = None  # on `end` rows: over the contact's life
    impulse_total_ns: float | None = None
    life_s: float | None = None
    at_start: bool = False  # touching at t = 0
    at_episode_end: bool = False


@dataclass(frozen=True, eq=False)
class ContactLog:
    schema_version: str
    seed: int
    events: tuple[ContactEvent, ...]


@dataclass(frozen=True)
class PrerollContact:
    """One row of preroll_contacts.jsonl (type "preroll_begin"): a contact that began at t <= 0."""

    t: float
    actor_a: str
    part_a: str
    actor_b: str
    part_b: str
    impulse: float | None = None
    relative_normal_speed_mps: float | None = None


@dataclass(frozen=True, eq=False)
class PrerollContactLog:
    schema_version: str
    seed: int
    events: tuple[PrerollContact, ...]


@dataclass(frozen=True, eq=False)
class SafetyEvents:
    """Time and hazard kind of every safety_events.jsonl row. Nothing else of a row is kept."""

    schema_version: str
    seed: int
    t: np.ndarray  # (N,) seconds on the episode clock (physics-step resolution)
    hazard: tuple[str, ...]  # cliff | shoreline | protectedactor | water


@dataclass(frozen=True, eq=False)
class HumanoidSteps:
    """Per physics step audit rows of a humanoid (humanoid_steps.jsonl); columns missing in a row are NaN."""

    t: np.ndarray  # (N,)
    columns: Mapping[str, np.ndarray]  # scalars (N,) and vectors (N, 3), keyed by the file's names


def _contact_event(path: Path, number: int, row: Mapping) -> ContactEvent:
    where = f"line {number}"
    num = lambda key: _optional(path, row, key, where, _number)  # noqa: E731
    vec = lambda key: None if row.get(key) is None else _vector(path, f"{where}.{key}", row[key], 3)  # noqa: E731
    flag = lambda key: row.get(key) is True  # noqa: E731
    return ContactEvent(
        event=_string(path, f"{where}.event", _get(path, row, "event", where)),
        t=_number(path, f"{where}.t", _get(path, row, "t", where)),
        actor_a=_string(path, f"{where}.actor_a", _get(path, row, "actor_a", where)),
        part_a=_string(path, f"{where}.part_a", _get(path, row, "part_a", where)),
        actor_b=_string(path, f"{where}.actor_b", _get(path, row, "actor_b", where)),
        part_b=_string(path, f"{where}.part_b", _get(path, row, "part_b", where)),
        impulse=num("impulse"), relative_speed=num("relative_speed"), separation_m=num("separation_m"),
        point=vec("point"), normal=vec("normal"), first_contact_t=num("first_contact_t"),
        impulse_peak_ns=num("impulse_peak_ns"), impulse_total_ns=num("impulse_total_ns"),
        life_s=num("life_s"), at_start=flag("at_start"), at_episode_end=flag("at_episode_end"))


def _seed(path: Path, header: Mapping) -> int:
    return _integer(path, "header.seed", _get(path, header, "seed", "header"))


def parse_contacts(raw: bytes, path: Path | str = "contacts.jsonl") -> ContactLog:
    path = Path(path)
    rows = _json_lines(path, raw)
    header = _header(path, rows, CONTACTS_SCHEMA)
    events = []
    for number, row in rows[1:]:
        row = _mapping(path, f"line {number}", row)
        if row.get("type") == "contact":  # rows of any other type are tolerated and skipped
            events.append(_contact_event(path, number, row))
    return ContactLog(CONTACTS_SCHEMA, _seed(path, header), tuple(events))


def parse_preroll_contacts(raw: bytes, path: Path | str = "preroll_contacts.jsonl") -> PrerollContactLog:
    path = Path(path)
    rows = _json_lines(path, raw)
    header = _header(path, rows, PREROLL_SCHEMA)
    events = []
    for number, row in rows[1:]:
        row = _mapping(path, f"line {number}", row)
        if row.get("type") != "preroll_begin":
            continue
        where = f"line {number}"
        events.append(PrerollContact(
            t=_number(path, f"{where}.t", _get(path, row, "t", where)),
            actor_a=_string(path, f"{where}.actor_a", _get(path, row, "actor_a", where)),
            part_a=_string(path, f"{where}.part_a", _get(path, row, "part_a", where)),
            actor_b=_string(path, f"{where}.actor_b", _get(path, row, "actor_b", where)),
            part_b=_string(path, f"{where}.part_b", _get(path, row, "part_b", where)),
            impulse=_optional(path, row, "impulse", where, _number),
            relative_normal_speed_mps=_optional(path, row, "relative_normal_speed_mps", where, _number)))
    return PrerollContactLog(PREROLL_SCHEMA, _seed(path, header), tuple(events))


def parse_safety_events(raw: bytes, path: Path | str = "safety_events.jsonl") -> SafetyEvents:
    path = Path(path)
    rows = _json_lines(path, raw)
    header = _header(path, rows, SAFETY_SCHEMA)
    times, hazards = [], []
    for number, row in rows[1:]:
        row = _mapping(path, f"line {number}", row)
        if row.get("type") == "safety_decision":
            where = f"line {number}"
            times.append(_number(path, f"{where}.t", _get(path, row, "t", where)))
            hazards.append(_string(path, f"{where}.hazard", _get(path, row, "hazard", where)))
    return SafetyEvents(SAFETY_SCHEMA, _seed(path, header), np.array(times, dtype=float), tuple(hazards))


def parse_humanoid_steps(raw: bytes, path: Path | str = "humanoid_steps.jsonl") -> HumanoidSteps:
    path = Path(path)
    rows = _json_lines(path, raw)
    columns = {name: np.full(len(rows), np.nan) for name in HUMANOID_SCALARS}
    columns.update({name: np.full((len(rows), 3), np.nan) for name in HUMANOID_VECTORS})
    for i, (number, row) in enumerate(rows):
        row = _mapping(path, f"line {number}", row)
        where = f"line {number}"
        _get(path, row, "t", where)
        for name in HUMANOID_SCALARS:
            if name in row:
                columns[name][i] = _number(path, f"{where}.{name}", row[name])
        for name in HUMANOID_VECTORS:
            if name in row:
                columns[name][i] = _vector(path, f"{where}.{name}", row[name], 3)
    return HumanoidSteps(t=columns["t"], columns=columns)


# ---- one episode, one execution ---------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Episode:
    """The logs of one simulated episode (the main one, or a control / forced-entry sub-episode)."""

    telemetry: Telemetry
    contacts: ContactLog
    preroll_contacts: PrerollContactLog
    safety_events: SafetyEvents
    humanoid_steps: HumanoidSteps | None  # None when the episode had no humanoid
    sha256: Mapping[str, str]  # relative path -> sha256 of every file read


def read_episode(directory: Path | str, *, prefix: str = "", hashes: dict[str, str] | None = None) -> Episode:
    """Parse the episode logs found directly in `directory`. `prefix` is put before the relative paths
    in the sha256 map (the sub-episodes use "control/" and "forced_entry/"). `hashes`, if given, is filled
    with the digest of every file as it is read, so it also holds the files read before a failure."""
    directory = Path(directory)
    own = {} if hashes is None else hashes
    read = lambda relative: _read_bytes(directory, relative, own, prefix)  # noqa: E731
    actors, rotations = read("telemetry/actors.csv"), read("telemetry/rotations.csv")
    telemetry = parse_telemetry(actors, rotations, directory / "telemetry")
    contacts = parse_contacts(read("contacts.jsonl"), directory / "contacts.jsonl")
    preroll = parse_preroll_contacts(read("preroll_contacts.jsonl"), directory / "preroll_contacts.jsonl")
    safety = parse_safety_events(read("safety_events.jsonl"), directory / "safety_events.jsonl")
    steps = None
    if (directory / "humanoid_steps.jsonl").exists():
        steps = parse_humanoid_steps(read("humanoid_steps.jsonl"), directory / "humanoid_steps.jsonl")
    return Episode(telemetry, contacts, preroll, safety, steps, dict(own))


@dataclass(frozen=True, eq=False)
class Evidence:
    """Everything read from one execution's evidence directory."""

    path: Path
    job: Job
    manifest: BuildManifest
    episode: Episode
    sha256: Mapping[str, str]  # relative path -> sha256 of the files read by read_evidence
    # sub-episodes are read on demand and kept; their file hashes are tracked per sub-episode
    _sub_episodes: dict = field(default_factory=dict, init=False, repr=False)
    _sub_hashes: dict = field(default_factory=dict, init=False, repr=False)

    @property
    def telemetry(self) -> Telemetry:
        return self.episode.telemetry

    @property
    def contacts(self) -> ContactLog:
        return self.episode.contacts

    @property
    def preroll_contacts(self) -> PrerollContactLog:
        return self.episode.preroll_contacts

    @property
    def safety_events(self) -> SafetyEvents:
        return self.episode.safety_events

    @property
    def humanoid_steps(self) -> HumanoidSteps | None:
        return self.episode.humanoid_steps

    def has_sub_episode(self, name: str) -> bool:
        return name in SUB_EPISODES and (self.path / name / "telemetry" / "actors.csv").is_file()

    def sub_episode(self, name: str) -> Episode:
        """The control or forced-entry episode of this execution (its bodies are manifest.control_bodies
        / forced_entry_bodies). Read on first use and kept. Its file hashes are keyed "<name>/..." and appear
        in `sha256_read()`, not in `sha256`."""
        if name not in SUB_EPISODES:
            raise ValueError(f"sub-episode must be one of {SUB_EPISODES}, got {name!r}")
        if name not in self._sub_episodes:
            hashes = self._sub_hashes.setdefault(name, {})
            self._sub_episodes[name] = read_episode(self.path / name, prefix=f"{name}/", hashes=hashes)
        return self._sub_episodes[name]

    def sha256_read(self) -> dict[str, str]:
        """The digest of every file read from this directory so far: those of `read_evidence` plus the
        sub-episode files read since (also the ones read before a sub-episode failed to parse)."""
        out = dict(self.sha256)
        for hashes in self._sub_hashes.values():
            out.update(hashes)
        return out


def read_evidence(directory: Path | str, *, hashes: dict[str, str] | None = None) -> Evidence:
    """Parse an execution's evidence directory; raises MissingEvidence / MalformedEvidence.

    `hashes`, if given, is filled with the digest of every file as it is read, so a caller that catches
    the error still knows which files were read."""
    directory = Path(directory)
    if not directory.is_dir():
        raise MissingEvidence(directory, "evidence directory not found")
    out = {} if hashes is None else hashes
    job_raw = _read_bytes(directory, "job.json", out)
    job = parse_job(_parse_json(directory / "job.json", job_raw), directory / "job.json")
    manifest_raw = _read_bytes(directory, "build_manifest.json", out)
    manifest = parse_manifest(_parse_json(directory / "build_manifest.json", manifest_raw),
                              directory / "build_manifest.json")
    episode_hashes: dict[str, str] = {}
    try:
        episode = read_episode(directory, hashes=episode_hashes)
    finally:
        out.update(episode_hashes)
    return Evidence(path=directory, job=job, manifest=manifest, episode=episode, sha256=dict(out))
