"""The dev-set index: which executions of the 108 old runs eval_v4 scores, and under which role.

A run record (data/{stage31,site}/records/*.json) lists its candidates, its executions and, when a
candidate was selected, a `selection`. This module reads ONLY these keys of a record (clean room,
DESIGN section 1.2): run_id, task_id, capability, task_kind, seed, candidates[].{candidate_id, round,
parent_id}, selection.{candidate_id, execution_index, replay_index}, and
executions[].{candidate_id, evidence_dir, purpose, seed, perturbations}. Nothing else of a record is
looked at, in particular no verification or verdict field. `legacy_run` (ruling R-D10b', v1.1) also reads the
job.json of each execution of one record, for its `scene_sha256` only.

Role rule (derived from the data, checked by `load_records`):

* `gen0` is the execution of the FIRST candidate (candidates[0], generation 0, no parent): the
  execution with that candidate_id and purpose "hazard". A record whose first candidate has no
  execution (a compile failure, nothing was run) has no gen0.
* `selected` is executions[selection.execution_index]; its candidate_id must equal
  selection.candidate_id and its purpose must be "hazard". A record with no selection has no
  `selected`: the evolution loop ended without choosing a candidate.
* `final` (ruling R-T1a) is for records with NO selection that executed a hazard candidate: the LAST
  executed hazard candidate (highest execution index; it is also the one of the highest generation, checked).
  It is never called `selected`. When that is the gen0 execution itself (a one-candidate record) there is
  no `final` entry. A record with a selection has no `final`.
* The `replay` executions (purpose "replay", the selected candidate run again with the same draw) are
  never scored; selection.replay_index is kept for information only. Executions of other evolved
  candidates (neither first, selected nor final) are not scored either.
* When gen0 and selected are the same execution, one entry per role is listed (the output file name
  carries the role), and `same_execution` is true on both.

A cell is (experiment, task_id, seed). One cell can have several record files (a relaunch). Only the
file that has executions is live; the others are `superseded_by` it. Several files with executions in
one cell is an error (ambiguous), not a guess.
"""

import functools
import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from eval_v4 import output

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_ROOT = REPO_ROOT / "data"
EXPERIMENTS = ("stage31", "site")
HAZARD = "hazard"
REPLAY = "replay"

# The only record keys this module is allowed to read (see the module docstring).
ALLOWED_TOP_KEYS = frozenset({
    "run_id", "task_id", "capability", "task_kind", "seed", "candidates", "selection", "executions",
})
ALLOWED_CANDIDATE_KEYS = frozenset({"candidate_id", "round", "parent_id"})
ALLOWED_SELECTION_KEYS = frozenset({"candidate_id", "execution_index", "replay_index"})
ALLOWED_EXECUTION_KEYS = frozenset({"candidate_id", "evidence_dir", "purpose", "seed", "perturbations"})


class DevsetError(ValueError):
    """A record does not fit the role rule or a cell is ambiguous; the message names the record."""


@dataclass(frozen=True)
class CandidateInfo:
    candidate_id: str
    generation: int  # the record's `round`
    parent_id: str | None  # lineage


@dataclass(frozen=True)
class ExecutionInfo:
    index: int  # position in the record's executions list (what output files call execution.index)
    candidate_id: str
    evidence_dir: str
    purpose: str  # "hazard" or "replay"
    seed: int  # the Unity seed of this execution (not the cell seed)
    perturbations: Mapping


@dataclass(frozen=True)
class SelectionInfo:
    candidate_id: str
    execution_index: int
    replay_index: int


@dataclass(frozen=True)
class RunRecord:
    experiment: str
    record_path: Path
    run_id: str
    task_id: str
    capability: int
    task_kind: str
    seed: int  # the cell seed (11, 22, 33 or 1..9 style), not an execution seed
    candidates: tuple[CandidateInfo, ...]
    executions: tuple[ExecutionInfo, ...]
    selection: SelectionInfo | None
    superseded_by: str | None = None  # run_id of the live record of the same cell

    @property
    def cell(self) -> tuple[str, str, int]:
        return (self.experiment, self.task_id, self.seed)

    @property
    def gen0_index(self) -> int | None:
        """Index of the gen0 execution, None if the first candidate was never executed."""
        if not self.candidates:
            return None
        first = self.candidates[0].candidate_id
        found = [e.index for e in self.executions if e.candidate_id == first and e.purpose == HAZARD]
        if len(found) > 1:
            raise DevsetError(f"{self.run_id}: first candidate has {len(found)} hazard executions")
        return found[0] if found else None

    @property
    def selected_index(self) -> int | None:
        """Index of the selected execution, None if the record has no selection."""
        return None if self.selection is None else self.selection.execution_index

    @property
    def final_index(self) -> int | None:
        """Index of the last executed hazard candidate of a record with no selection (the `final` role),
        None if there is a selection or nothing was executed. May equal `gen0_index`."""
        if self.selection is not None:
            return None
        hazards = [e for e in self.executions if e.purpose == HAZARD]
        if not hazards:
            return None
        generation = {c.candidate_id: c.generation for c in self.candidates}
        last = hazards[-1]
        if generation.get(last.candidate_id) != max(generation.get(e.candidate_id, -1) for e in hazards):
            raise DevsetError(f"{self.run_id}: the last hazard execution is not of the newest executed candidate")
        return last.index


@dataclass(frozen=True)
class DevsetEntry:
    """One execution to score, under one role."""

    experiment: str
    run_id: str
    task_id: str
    capability: int
    task_kind: str
    seed: int
    role: str
    index: int
    execution: ExecutionInfo
    gen0: ExecutionInfo  # the gen0 execution of the same record (itself when role == "gen0")
    same_execution: bool  # the record's selected execution is its gen0 execution (False if it has no selection)
    record_path: Path

    def __post_init__(self):
        if self.role not in output.ROLES:
            raise ValueError(f"role must be one of {output.ROLES}, got {self.role!r}")

    @property
    def evidence_path(self) -> Path:
        return Path(self.execution.evidence_dir)


def _require(raw: Mapping, key: str, kind: type, where: str):
    """raw[key], which must be of type `kind` (a bool is not accepted as an int)."""
    value = raw[key] if key in raw else None
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise DevsetError(f"{where}: {key!r} must be a {kind.__name__}, got {value!r}")
    return value


def parse_record(raw: object, *, experiment: str, record_path: Path) -> RunRecord:
    """Build a RunRecord reading only the allowed keys of `raw` (a parsed record)."""
    where = str(record_path)
    if not isinstance(raw, Mapping):
        raise DevsetError(f"{where}: a record must be a JSON object")
    run_id = _require(raw, "run_id", str, where)
    where = f"{record_path.name} ({run_id})"
    candidates = []
    for position, item in enumerate(_require(raw, "candidates", list, where)):
        w = f"{where}: candidates[{position}]"
        if not isinstance(item, Mapping):
            raise DevsetError(f"{w}: must be an object")
        parent = item["parent_id"] if "parent_id" in item else None
        if parent is not None and not isinstance(parent, str):
            raise DevsetError(f"{w}: parent_id must be a string or null")
        candidates.append(CandidateInfo(
            _require(item, "candidate_id", str, w), _require(item, "round", int, w), parent))
    executions = []
    for position, item in enumerate(_require(raw, "executions", list, where)):
        w = f"{where}: executions[{position}]"
        if not isinstance(item, Mapping):
            raise DevsetError(f"{w}: must be an object")
        executions.append(ExecutionInfo(
            position, _require(item, "candidate_id", str, w), _require(item, "evidence_dir", str, w),
            _require(item, "purpose", str, w), _require(item, "seed", int, w),
            dict(_require(item, "perturbations", dict, w))))
    selection = None
    raw_selection = raw["selection"] if "selection" in raw else None
    if raw_selection is not None:
        if not isinstance(raw_selection, Mapping):
            raise DevsetError(f"{where}: selection must be an object or null")
        w = f"{where}: selection"
        selection = SelectionInfo(
            _require(raw_selection, "candidate_id", str, w),
            _require(raw_selection, "execution_index", int, w),
            _require(raw_selection, "replay_index", int, w))
    record = RunRecord(
        experiment=experiment, record_path=record_path, run_id=run_id,
        task_id=_require(raw, "task_id", str, where), capability=_require(raw, "capability", int, where),
        task_kind=_require(raw, "task_kind", str, where), seed=_require(raw, "seed", int, where),
        candidates=tuple(candidates), executions=tuple(executions), selection=selection)
    _check_roles(record)
    return record


def _check_roles(record: RunRecord) -> None:
    where = f"{record.record_path.name} ({record.run_id})"
    if record.candidates:
        first = record.candidates[0]
        if first.generation != 0 or first.parent_id is not None:
            raise DevsetError(f"{where}: first candidate is not a generation-0 root")
    record.gen0_index  # raises if more than one hazard execution of the first candidate
    record.final_index  # raises if the last hazard execution is not of the newest executed candidate
    sel = record.selection
    if sel is None:
        return
    if not 0 <= sel.execution_index < len(record.executions):
        raise DevsetError(f"{where}: selection.execution_index {sel.execution_index} out of range")
    chosen = record.executions[sel.execution_index]
    if chosen.candidate_id != sel.candidate_id or chosen.purpose != HAZARD:
        raise DevsetError(f"{where}: selection does not point to the hazard execution of its candidate")
    if not 0 <= sel.replay_index < len(record.executions):
        raise DevsetError(f"{where}: selection.replay_index {sel.replay_index} out of range")
    replay = record.executions[sel.replay_index]
    if replay.candidate_id != sel.candidate_id or replay.purpose != REPLAY:
        raise DevsetError(f"{where}: selection.replay_index does not point to the replay of its candidate")


def _mark_superseded(records: list[RunRecord]) -> list[RunRecord]:
    cells: dict[tuple, list[RunRecord]] = {}
    for record in records:
        cells.setdefault(record.cell, []).append(record)
    out = []
    for record in records:
        group = cells[record.cell]
        live = [r for r in group if r.executions]
        if len(live) > 1:
            raise DevsetError(f"cell {record.cell}: {len(live)} record files have executions "
                              f"({', '.join(r.run_id for r in live)}); cannot tell which is live")
        if len(group) > 1 and live and not record.executions:
            record = replace(record, superseded_by=live[0].run_id)
        out.append(record)
    return out


def load_records(root: Path | str | None = None, experiments: Iterable[str] = EXPERIMENTS) -> list[RunRecord]:
    """All record files of the dev set, sorted by (experiment, run_id); root defaults to the repo's data/."""
    root = DATA_ROOT if root is None else Path(root)
    records = []
    for experiment in experiments:
        if experiment not in EXPERIMENTS:
            raise ValueError(f"experiment must be one of {EXPERIMENTS}, got {experiment!r}")
        for path in sorted((root / experiment / "records").glob("*.json")):
            records.append(parse_record(json.loads(path.read_text(encoding="utf-8")),
                                        experiment=experiment, record_path=path))
    return _mark_superseded(records)


def entries_of(record: RunRecord) -> list[DevsetEntry]:
    """The executions to score for one record: gen0 first, then selected, or else final (each only if it exists)."""
    gen0_index, selected_index, final_index = record.gen0_index, record.selected_index, record.final_index
    if gen0_index is None:
        if selected_index is not None:
            raise DevsetError(f"{record.run_id}: a selection without a gen0 execution")
        return []
    gen0 = record.executions[gen0_index]
    same = selected_index == gen0_index
    roles = [("gen0", gen0_index)]
    if selected_index is not None:
        roles.append(("selected", selected_index))
    elif final_index is not None and final_index != gen0_index:
        roles.append(("final", final_index))
    return [
        DevsetEntry(
            experiment=record.experiment, run_id=record.run_id, task_id=record.task_id,
            capability=record.capability, task_kind=record.task_kind, seed=record.seed, role=role,
            index=index, execution=record.executions[index], gen0=gen0, same_execution=same,
            record_path=record.record_path)
        for role, index in roles
    ]


def unscored_executions(record: RunRecord) -> list[tuple[ExecutionInfo, str]]:
    """Executions of a record that no entry points to, each with the reason."""
    scored = {e.index for e in entries_of(record)}
    out = []
    for execution in record.executions:
        if execution.index in scored:
            continue
        reason = ("replay of the selected candidate" if execution.purpose == REPLAY
                  else "candidate that is neither the first, the selected nor the final one")
        out.append((execution, reason))
    return out


def devset_index(root: Path | str | None = None) -> list[DevsetEntry]:
    """Every (execution, role) of the dev set, ordered by (experiment, run_id, role)."""
    return [entry for record in load_records(root) for entry in entries_of(record)]


@dataclass(frozen=True)
class TaskCounts:
    experiment: str
    task_id: str
    records: int  # record files
    cells: int  # distinct (task, seed) cells
    executions: int  # every execution listed in the records, replays included
    gen0: int
    selected: int
    final: int  # records with no selection whose last executed candidate is not gen0
    same: int  # selected entries that are the gen0 execution


def counts_per_task(records: list[RunRecord]) -> list[TaskCounts]:
    tasks: dict[tuple[str, str], list[RunRecord]] = {}
    for record in records:
        tasks.setdefault((record.experiment, record.task_id), []).append(record)
    out = []
    for (experiment, task_id), group in sorted(tasks.items()):
        entries = [e for r in group for e in entries_of(r)]
        out.append(TaskCounts(
            experiment=experiment, task_id=task_id, records=len(group),
            cells=len({r.seed for r in group}), executions=sum(len(r.executions) for r in group),
            gen0=sum(e.role == "gen0" for e in entries), selected=sum(e.role == "selected" for e in entries),
            final=sum(e.role == "final" for e in entries),
            same=sum(e.role == "selected" and e.same_execution for e in entries)))
    return out


def format_listing(records: list[RunRecord]) -> str:
    """The text of `python -m eval_v4 devset --list`."""
    rows = counts_per_task(records)
    entries = [e for r in records for e in entries_of(r)]
    lines = [f"{'experiment':<9} {'task_id':<10} {'records':>7} {'cells':>5} {'executions':>10} "
             f"{'gen0':>5} {'selected':>8} {'final':>5} {'selected=gen0':>13}"]
    for row in rows:
        lines.append(f"{row.experiment:<9} {row.task_id:<10} {row.records:>7} {row.cells:>5} "
                     f"{row.executions:>10} {row.gen0:>5} {row.selected:>8} {row.final:>5} {row.same:>13}")
    cells = {r.cell for r in records}
    per_experiment = ", ".join(
        f"{e} {len({c for c in cells if c[0] == e})}" for e in EXPERIMENTS)
    superseded = [r for r in records if r.superseded_by]
    present = sum(entry.evidence_path.is_dir() for entry in entries)
    lines += [
        "",
        f"records: {len(records)} files, {len(cells)} cells ({per_experiment}); "
        f"{len(superseded)} superseded file(s)"
        + "".join(f"\n  superseded {r.run_id} ({r.task_id} seed {r.seed}) by {r.superseded_by}" for r in superseded),
        f"executions in records: {sum(len(r.executions) for r in records)} "
        f"(hazard {sum(e.purpose == HAZARD for r in records for e in r.executions)}, "
        f"replay {sum(e.purpose == REPLAY for r in records for e in r.executions)})",
        f"entries to score: {len(entries)} (gen0 {sum(e.role == 'gen0' for e in entries)}, "
        f"selected {sum(e.role == 'selected' for e in entries)}, final {sum(e.role == 'final' for e in entries)}); "
        f"distinct executions {len({(e.run_id, e.index) for e in entries})}",
        f"unscored executions: "
        f"{sum(why.startswith('replay') for r in records for _, why in unscored_executions(r))} replays, "
        f"{sum(why.startswith('candidate') for r in records for _, why in unscored_executions(r))} hazard "
        f"executions of candidates that are neither the first, the selected nor the final one",
        f"records without a gen0 execution: {sum(r.gen0_index is None for r in records)}; "
        f"without a selection: {sum(r.selection is None for r in records)}",
        f"evidence directories present: {present} of {len(entries)} entries",
    ]
    return "\n".join(lines)


PINNED_RUN_IDS_PATH = Path(__file__).resolve().parent / "defaults" / "devset_run_ids.json"
PINNED_SCHEMA = "eval_v4/devset_run_ids/v1"


@functools.lru_cache(maxsize=1)
def pinned_devset() -> dict:
    """defaults/devset_run_ids.json (review I3): the dev set's run_ids as pinned, with `_sha256` of the file."""
    try:
        raw = PINNED_RUN_IDS_PATH.read_bytes()
        doc = json.loads(raw)
    except (OSError, ValueError) as exc:
        raise DevsetError(f"{PINNED_RUN_IDS_PATH}: cannot read the pinned dev-set run_ids: {exc}") from exc
    ids = doc.get("run_ids") if isinstance(doc, Mapping) else None
    if doc.get("schema") != PINNED_SCHEMA or not isinstance(ids, list) or len(set(ids)) != len(ids) \
            or doc.get("count") != len(ids) or not all(isinstance(i, str) for i in ids):
        raise DevsetError(f"{PINNED_RUN_IDS_PATH}: not a {PINNED_SCHEMA} list of unique run_ids with its count")
    return {**doc, "_sha256": hashlib.sha256(raw).hexdigest()}


@functools.lru_cache(maxsize=4)
def devset_run_ids(root: Path | str | None = None) -> frozenset[str]:
    """The run_ids of the dev set (ruling R-D10b; condition (1) of R-D10b', see `legacy_run`): the pinned list
    (defaults/devset_run_ids.json),
    checked against the record files data/{stage31,site}/records/*.json (only their `run_id` is read). DevsetError
    when a records directory is missing or the run_ids differ from the pinned list (a new record must not silently
    become legacy, review I3)."""
    pinned = frozenset(pinned_devset()["run_ids"])
    root = DATA_ROOT if root is None else Path(root)
    ids = set()
    for experiment in EXPERIMENTS:
        directory = root / experiment / "records"
        if not directory.is_dir():
            raise DevsetError(f"{directory}: the dev-set records directory is missing (the legacy runs cannot be told)")
        for path in sorted(directory.glob("*.json")):
            run_id = json.loads(path.read_text(encoding="utf-8")).get("run_id")
            if isinstance(run_id, str):
                ids.add(run_id)
    if ids != pinned:
        raise DevsetError(f"the dev-set records under {root} differ from {PINNED_RUN_IDS_PATH.name}: not pinned "
                          f"{sorted(ids - pinned)[:12]}, missing {sorted(pinned - ids)[:12]}")
    return pinned


# ---- ruling R-D10b' (eval_v4 v1.1, PM R197): which runs are legacy ---------------------------------------------------

LEGACY_RULING = ("R-D10b' (eval_v4 v1.1, PM R197): a run is legacy iff it is not a template run, its run_id is in the "
                 "pinned dev set (defaults/devset_run_ids.json) AND the job.json scene_sha256 of the scored execution "
                 "equals the job.json scene_sha256 of at least one execution of the dev-set record with that run_id")
SCENE_SHA256 = re.compile(r"[0-9a-f]{64}")  # a scene_sha256 is 64 lowercase hex digits; anything else fails closed


def _valid_scene_sha256(value: object) -> bool:
    return isinstance(value, str) and SCENE_SHA256.fullmatch(value) is not None


@functools.lru_cache(maxsize=4)
def _records_by_run_id(root: Path) -> dict[str, tuple[RunRecord, ...]]:
    try:
        records = load_records(root)
    except DevsetError as exc:
        raise DevsetError(f"ruling R-D10b': the dev-set records under {root} cannot be read: {exc}") from exc
    except (OSError, ValueError) as exc:
        raise DevsetError(f"ruling R-D10b': the dev-set records under {root} cannot be read: "
                          f"{exc.__class__.__name__}: {exc}") from exc
    out: dict[str, list[RunRecord]] = {}
    for record in records:
        out.setdefault(record.run_id, []).append(record)
    return {run_id: tuple(group) for run_id, group in out.items()}


@functools.lru_cache(maxsize=256)
def _dev_record_scene_sha256s(run_id: str, root: Path) -> tuple[str, frozenset[str]]:
    from eval_v4.evidence import EvidenceError, read_job  # job.json only, nothing else of the evidence

    group = _records_by_run_id(root).get(run_id, ())
    if len(group) != 1:
        raise DevsetError(f"ruling R-D10b': {len(group)} dev-set record files carry run_id {run_id} under {root} "
                          "(exactly one is needed to compare scene hashes)")
    record = group[0]
    shas = set()
    for execution in record.executions:
        where = f"ruling R-D10b': dev-set record {run_id} executions[{execution.index}] ({execution.evidence_dir})"
        try:
            job, _ = read_job(execution.evidence_dir)
        except (EvidenceError, OSError) as exc:
            raise DevsetError(f"{where}: job.json not readable: {exc}") from exc
        if job.scene_sha256 is None:
            raise DevsetError(f"{where}: job.json has no scene_sha256")
        if not _valid_scene_sha256(job.scene_sha256):
            raise DevsetError(f"{where}: job.json scene_sha256 {job.scene_sha256!r} is not 64 lowercase hex digits")
        shas.add(job.scene_sha256)
    relative = record.record_path.relative_to(root).as_posix() if record.record_path.is_relative_to(root) \
        else record.record_path.as_posix()
    return relative, frozenset(shas)


def dev_record_scene_sha256s(run_id: str, root: Path | str | None = None) -> tuple[str, frozenset[str]]:
    """Ruling R-D10b': the dev-set record of `run_id` (its path relative to `root`) and the job.json `scene_sha256` (the
    compiled scene spec hash, = build_receipt spec_sha256) of every one of its executions, replays included. Reads the
    records' allowed keys and each execution's job.json, nothing else. DevsetError (never a guess, review I3) when the
    records cannot be read, the run_id has not exactly one record, or any execution's job.json cannot be read or has no
    well-formed scene_sha256 (64 lowercase hex digits). Conservative (review M1): one unreadable job.json fails the
    record closed even when another of its executions would match."""
    return _dev_record_scene_sha256s(run_id, DATA_ROOT if root is None else Path(root))


def legacy_run(run_id: str, scene_sha256: str | None, root: Path | str | None = None) -> tuple[bool, dict | None]:
    """Ruling R-D10b' (v1.1; replaces R-D10b's dev-set membership by run_id): whether a NON-template run is legacy.
    `scene_sha256` is the scored execution's job.json scene_sha256. The single place eval_v4 decides it (a template
    run is never legacy and is not looked up at all; the caller checks that first).

    Returns (legacy, note). `note` is None unless the run_id is a dev-set run_id and no execution of its dev record has
    the scored scene hash, the only case where v1.1 decides otherwise than v1.0; it then says why the run is new.
    DevsetError when the dev set cannot be told (`devset_run_ids`), the scored job has no well-formed scene_sha256 (64
    lowercase hex digits) while its run_id is a dev-set one, or the dev record / its job.json files cannot be read."""
    if run_id not in devset_run_ids(root):
        return False, None
    if not isinstance(scene_sha256, str):
        raise DevsetError(f"ruling R-D10b': run_id {run_id} is in the dev set but the scored execution's job.json has "
                          "no scene_sha256 (the compiled scene hash is needed to tell a legacy run)")
    if not _valid_scene_sha256(scene_sha256):
        raise DevsetError(f"ruling R-D10b': run_id {run_id} is in the dev set but the scored execution's job.json "
                          f"scene_sha256 {scene_sha256!r} is not 64 lowercase hex digits")
    record, shas = dev_record_scene_sha256s(run_id, root)
    if scene_sha256 in shas:
        return True, None
    return False, {"ruling": LEGACY_RULING, "run_id_in_dev_set": True, "scene_sha256": scene_sha256,
                   "dev_record": record, "dev_record_scene_sha256": sorted(shas)}


def dev_scene_table(root: Path | str | None = None) -> dict[str, list[str]]:
    """Provenance of R-D10b' condition (2): {run_id: the sorted DISTINCT job.json scene_sha256 values of all executions
    of its dev record (replays included; [] for a record with no executions)} for every pinned dev-set run_id. Same
    reading and fail-closed checks as `dev_record_scene_sha256s`."""
    return {run_id: sorted(dev_record_scene_sha256s(run_id, root)[1]) for run_id in sorted(devset_run_ids(root))}


def dev_scene_table_sha256(root: Path | str | None = None) -> str:
    """sha256 (hex) of `dev_scene_table` as canonical JSON: sort_keys, separators (",", ":"), ASCII, UTF-8, no
    trailing newline."""
    text = json.dumps(dev_scene_table(root), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
