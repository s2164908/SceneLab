"""One-off exporter: the WP7 locked-physics rerun (v4-1) into data/v4/wp7_locked/.

Reads the cold store (``/mnt/cold/scenelab-isarc27/v4/wp7-locked/`` by default, read only; nothing from it is
imported or executed) and copies, byte for byte, per segment (``stage31``: 9 capabilities x C/O1/O2 x seeds
11/22/33 = 81 cells; ``site``: W1-W3 x seeds 11/22/33 = 27 cells; registration WP7-v1 section 5.6):

* ``<segment>/run_info.json`` and ``<segment>/raw/{ledger.jsonl,physics_lock.json}``;
* every attempt's ``raw/runs/<run_id>/record.json`` -> ``records/<run_id>.json``;
* every ``raw/runs/<run_id>/evidence/pipeline/physics_lock.jsonl`` -> ``physics_lock/<run_id>.jsonl`` (only runs
  that evolved have one; the registration's text says ``runs/<run_id>/physics_lock.jsonl``, the files are under
  ``evidence/pipeline/``).

Computed, per segment: ``calls_cost.json`` (per run: the number of calls, input and output tokens and the usd
summed over the run's ``evidence/pipeline/calls.jsonl``, and nothing else) and ``models.json`` (per run: the
calls per ``served_model`` value of those calls, how many have an empty or missing one, and the ``model_id`` values). One file for both: ``provenance.json`` (the
execution notes' sha256, the text of the driver's ERROR/STOP markers, what marked each segment finished, the
code heads and branches, retries, and ``final``: true only when one ``--segment both`` export held both segments
complete).

Before writing anything it checks, and raises ``ExportError`` otherwise (also for malformed input): the
registration and execution-note shas (the three notes must exist); ``run_info.json``'s runtime lock sha256, code commit, ``physics_lock``,
budget, memory and model configuration, and that the later code heads of EXECUTION-NOTE-C-2.md are written in
that note; the physics_lock marker (schema, the nine locked fields); the ledger header's frozen order, task set
and model lock against run_info and against v1's; the cell set against v1's (derived from ``data/<segment>/``:
the official records of the readout, mapped by (task_id, seed)); every record's run_id, task, seed, capability
and task kind; every ledger attempt's record digest (sha256 of the record as compact JSON with sorted keys),
status and outcome code; no run directory that the ledger does not list; every physics_lock.jsonl row's schema
and shape; a calls.jsonl for every run. Several attempts for one cell are exported (all their records) and
reported in ``provenance.json``; the analysis uses the last attempt of a cell. A segment without a finish marker
(the driver's ``DONE`` file, or its ``<segment> matrix complete`` line in ``logs/driver.log``) or with fewer cells
than expected is refused unless ``--allow-partial`` (for the pipeline test; its output is never committed).
Every file is registered in ``data/MANIFEST.json`` with the code head the cells ran on as ``ref`` and its
cold-store path as ``original_path``; the segment-level files (run_info, marker, ledger, calls_cost, models) also
carry the execution notes' sha256 and the code heads as extra fields. ``run_info.json`` keeps the head written
before EXECUTION-NOTE-C-2.md (b312e27d, 9e8e340e); that note says the cells ran on the later heads (d08475c6 on
isarc27/v4-frozen-rc3, 96462b16 on isarc27/v4-wp7-site-run) and that run_info stays as written, so both are
checked and recorded. Deterministic; not part of ``make_all``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Final

from analysis.execution import TASK_SETS, load_records, official_records
from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry
from analysis.site import PHRASINGS, SEEDS, SITE_TASKS

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp7-locked")
OUT_DIR: Final = "data/v4/wp7_locked"

REGISTRATION_FILE: Final = "WP7-v1.md"
REGISTRATION_SHA256: Final = "f97ac4692413172120072a2db1a7fd2b79d1d99ce68f892904f9374a0a347571"
RUN_INFO_SCHEMA: Final = "isarc27-v4-wp7-locked-run-info/v1"
MARKER_SCHEMA: Final = "isarc27-v4-physics-lock-marker/v1"
LOCK_ROW_SCHEMA: Final = "isarc27-v4-physics-lock/v1"
CALLS_COST_SCHEMA: Final = "isarc27-v4-wp7-calls-cost/v1"
MODELS_SCHEMA: Final = "isarc27-v4-wp7-models/v1"
PROVENANCE_SCHEMA: Final = "isarc27-v4-wp7-locked-export/v1"
NOTE_FILE: Final = "EXECUTION-NOTE-C.md"
NOTE_2_FILE: Final = "EXECUTION-NOTE-C-2.md"
NOTE_3_FILE: Final = "EXECUTION-NOTE-C-3.md"  # the driver versions; R129's edit applies from cell-003
# WP7-v1 section 5.1 (the nine locked fields), as the run's marker file lists them.
LOCKED_FIELDS: Final = (
    "materials",
    "material_pairs",
    "part_materials",
    "part_collisions",
    "bodies[].mass_kg",
    "stepping",
    "buoyancy",
    "stabiliser",
    "base_scene/robots/*/payload/mass_kg",
)
_ROW_KEYS: Final = ("child_id_after", "child_id_before", "deviations", "locked_fields", "parent_id", "refused",
                    "round", "run_label", "schema_version")
_DEVIATION_KEYS: Final = ("action", "child_value", "locked_value", "path")


class ExportError(ValueError):
    """The cold store does not hold a complete, consistent locked rerun segment."""


@dataclass(frozen=True)
class SegmentSpec:
    """What the registration and the execution notes fix for one segment."""

    name: str  # "stage31" or "site": the cold-store directory and the data/<name> of the v1 run
    ledger_matrix: str  # the ledger header's frozen.matrix
    runtime_lock_sha256: str
    run_info_head: str  # run_info.json's git_head (EXECUTION-NOTE-C.md)
    later_head: str  # the head the cells ran on (EXECUTION-NOTE-C-2.md)
    later_branch: str  # the branch that head is on, as EXECUTION-NOTE-C-2.md names it
    order_sha256: str  # v1's matrix order (WP7-v1 section 5.6: v1's cells in v1's order)
    task_set_sha256: str
    model_lock_sha256: str
    capabilities: tuple[int, ...]
    task_kinds: tuple[str, ...]
    seeds: tuple[int, ...]
    cells: int


SPECS: Final = {
    "stage31": SegmentSpec(
        name="stage31",
        ledger_matrix="official",
        # the value Lane C recorded in stage31/run_info.json (WP7-v1 5.6 asks for v1's recorded runtime lock;
        # v1's own record of it is not in this repository)
        runtime_lock_sha256="26787548ef1f1a05d5522aa1000885018d8071623cbd0f5fd39bdf4781e8fe79",
        run_info_head="b312e27d181396d162ab132aefb2f78267bab2dd",
        later_head="d08475c6ca79b2e9ac4058dc999d9a1679647800",
        later_branch="isarc27/v4-frozen-rc3",
        # v1's: data/stage31/gate_record.json matrix_order_sha256; the header of v1's raw ledger
        # (/data/scenelab-stage31/runs/benchmark/ledger.jsonl) for the task set and the model lock
        order_sha256="0ea6ae222748e9b9e75bc397693fc7690f4eab683620b9527a5003f5589dface",
        task_set_sha256="9c59306f2ef2d28c8c45173bf40b8eaf8d23080f057a59cc508ff8164aa58ee4",
        model_lock_sha256="486dcced4b21ee45ddf85847eb15a04860532b941e78a67ae27ddd9126bcf00b",
        capabilities=tuple(range(1, 10)),
        task_kinds=TASK_SETS,
        seeds=SEEDS,
        cells=81,
    ),
    "site": SegmentSpec(
        name="site",
        ledger_matrix="site",
        runtime_lock_sha256="a69a42c47b9e5c5e3e3293cf9d4a362c4ec8a99d47b42df2e092bb07e48e553d",  # WP7-v1 5.6
        run_info_head="9e8e340e459a730421a5b2dba45beba78e7043b0",
        later_head="96462b1618208e657b75a4ab3eb7ac1855d6a91e",
        later_branch="isarc27/v4-wp7-site-run",
        order_sha256="cd4cf3798e649044bdb003b38cf9579ca17c0ccccf732652fed95baa4fbc4728",  # data/site/run_info.json
        task_set_sha256="15dc36f9bb3ce2bdb16b245fe2c0874c8132fffed385ce268cb7ad919156054d",
        model_lock_sha256="b36653b7e59096c2c9b5140aab8885920552ae5a442f24760d31bc2d66a92915",
        capabilities=tuple(sorted(SITE_TASKS)),
        task_kinds=PHRASINGS,
        seeds=SEEDS,
        cells=27,
    ),
}
SEGMENTS: Final = tuple(SPECS)

Cell = tuple[str, int]  # (task_id, seed)


@dataclass(frozen=True)
class Collected:
    files: dict[str, tuple[bytes, str]]  # path under data/v4/wp7_locked/<segment>/ -> (bytes, original path)
    info: dict  # this segment's entry of provenance.json
    notes: dict[str, str]  # execution note file -> sha256 (the whole source, not per segment)
    markers: dict[str, str]  # driver marker file -> text


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record_digest(record: Mapping) -> str:
    """The ledger's ``run_record_sha256``: sha256 of the record as compact JSON with sorted keys."""
    return _sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def _json(data: bytes | str, what: str) -> object:
    try:
        return json.loads(data)
    except ValueError as error:
        raise ExportError(f"{what}: not JSON ({error})") from None


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


# ---------- v1's cells ----------


def v1_cells(root: Path, spec: SegmentSpec) -> dict[Cell, tuple[int, str]]:
    """(task_id, seed) -> (capability, task_kind) of v1's official runs, from ``data/<segment>/``; refuses
    anything but the registered grid."""
    directory = root / "data" / spec.name
    try:
        readout = json.loads((directory / "readout.json").read_text(encoding="utf-8"))
        official, _ = official_records(readout, load_records(directory / "records"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ExportError(f"cannot derive v1's cells from {directory}: {error!r}") from None
    cells: dict[Cell, tuple[int, str]] = {}
    for record in official:
        key = (record["task_id"], record["seed"])
        if key in cells:
            raise ExportError(f"v1 {spec.name}: two official runs for {key}")
        cells[key] = (record["capability"], record["task_kind"])
    grid = {(c, k, s) for c in spec.capabilities for k in spec.task_kinds for s in spec.seeds}
    if len(cells) != spec.cells or {(c, k, key[1]) for key, (c, k) in cells.items()} != grid:
        raise ExportError(f"v1 {spec.name}: the official runs are not the registered {spec.cells}-cell grid")
    return cells


# ---------- markers ----------


def segment_finished(source: Path, name: str) -> str | None:
    """What says the segment is finished: the driver's ``DONE`` file (written after both matrices) or its log
    line ``driver: <name> matrix complete``; None if neither exists."""
    if (source / "DONE").is_file():
        return "DONE"
    try:
        lines = (source / "logs/driver.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    suffix = f"driver: {name} matrix complete"
    return f"logs/driver.log: {suffix}" if any(line.endswith(suffix) for line in lines) else None


def _source_notes(source: Path) -> dict[str, str]:
    notes = {p.name: _sha256(_read(p)) for p in sorted(source.glob("EXECUTION-NOTE-C*.md"))}
    for required in (NOTE_FILE, NOTE_2_FILE, NOTE_3_FILE):
        if required not in notes:
            raise ExportError(f"{source}: {required} is missing")
    return notes


def _source_markers(source: Path) -> dict[str, str]:
    """The text of the driver's ``ERROR*`` and ``STOP*`` marker files (short one-line files)."""
    markers = {}
    for pattern in ("ERROR*", "STOP*"):
        for path in sorted(source.glob(pattern)):
            if path.is_file():
                markers[path.name] = _read(path).decode("utf-8", errors="replace")
    return markers


# ---------- one segment ----------


def _check_run_info(run_info: Mapping, marker: Mapping, header: Mapping, spec: SegmentSpec, notes: Mapping[str, str],
                    note_2: str) -> None:
    def need(condition: bool, message: str) -> None:
        if not condition:
            raise ExportError(f"{spec.name}: {message}")

    need(run_info.get("schema") == RUN_INFO_SCHEMA, f"run_info.json schema {run_info.get('schema')!r}")
    need(run_info.get("registration") == {"file": REGISTRATION_FILE, "sha256": REGISTRATION_SHA256},
         "run_info.json does not name WP7-v1.md with its registered sha256")
    need(run_info.get("execution_note") == {"file": NOTE_FILE, "sha256": notes[NOTE_FILE]},
         f"run_info.json's execution note differs from {NOTE_FILE} in the cold store")
    need(run_info.get("runtime_lock_sha256") == spec.runtime_lock_sha256,
         f"runtime lock sha256 {run_info.get('runtime_lock_sha256')!r} is not {spec.runtime_lock_sha256}")
    need(run_info.get("git_head") == spec.run_info_head,
         f"git_head {run_info.get('git_head')!r} is not the {spec.run_info_head} of {NOTE_FILE}")
    need(f"{spec.later_branch} = {spec.later_head}" in note_2,
         f"{NOTE_2_FILE} does not name the head {spec.later_head} on branch {spec.later_branch}")
    need(run_info.get("physics_lock") is True, "run_info.json: physics_lock is not true")
    need(run_info.get("model_configuration") == "haiku-benchmark-v1", "run_info.json: model configuration")
    need(run_info.get("memory") == "off", "run_info.json: memory is not off")
    need(run_info.get("budget_usd_per_run") == "2", "run_info.json: budget per run is not US$2")
    for field, expected in (("order_sha256", spec.order_sha256), ("task_set_sha256", spec.task_set_sha256),
                            ("model_lock_sha256", spec.model_lock_sha256)):
        need(run_info.get(field) == expected, f"run_info.json {field} is not v1's {expected}")
    need(marker.get("schema_version") == MARKER_SCHEMA, f"physics_lock.json schema {marker.get('schema_version')!r}")
    need(marker.get("physics_lock") is True, "physics_lock.json: physics_lock is not true")
    need(marker.get("locked_fields") == list(LOCKED_FIELDS), "physics_lock.json: not the nine locked fields")
    frozen = header.get("frozen")
    need(isinstance(frozen, dict), "ledger.jsonl: no header")
    for field, expected in (("matrix", spec.ledger_matrix), ("matrix_order_sha256", spec.order_sha256),
                            ("task_set_sha256", spec.task_set_sha256), ("model_lock_sha256", spec.model_lock_sha256),
                            ("model_configuration", "haiku-benchmark-v1"), ("memory_enabled", False)):
        need(frozen.get(field) == expected, f"ledger header {field} {frozen.get(field)!r}, expected {expected!r}")


def _parse_ledger(ledger: bytes, spec: SegmentSpec) -> tuple[Mapping, list[Mapping]]:
    entries = []
    for number, line in enumerate(ledger.decode("utf-8").splitlines(), 1):
        if line.strip():
            entries.append(_json(line, f"{spec.name} ledger.jsonl line {number}"))
    headers = [e for e in entries if isinstance(e, dict) and e.get("type") == "header"]
    if len(headers) != 1 or entries[0] is not headers[0]:
        raise ExportError(f"{spec.name}: ledger.jsonl does not start with exactly one header")
    return headers[0], [e for e in entries if isinstance(e, dict) and e.get("type") == "attempt"]


def _check_lock_rows(data: bytes, run_id: str, path: Path) -> None:
    for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = _json(line, f"{path} line {number}")
        where = f"{path} line {number}"
        if not isinstance(row, dict) or row.get("schema_version") != LOCK_ROW_SCHEMA:
            raise ExportError(f"{where}: schema is not {LOCK_ROW_SCHEMA}")
        if sorted(row) != sorted(_ROW_KEYS):
            raise ExportError(f"{where}: keys {sorted(row)} differ from the schema's")
        if row["run_label"] != run_id:
            raise ExportError(f"{where}: run_label {row['run_label']!r} is not the run {run_id}")
        if not isinstance(row["refused"], bool) or not isinstance(row["round"], int) or isinstance(row["round"], bool):
            raise ExportError(f"{where}: refused or round has the wrong type")
        if row["child_id_after"] is None and not row["refused"]:
            raise ExportError(f"{where}: no child id after the lock although the step was not refused")
        if not isinstance(row["deviations"], list):
            raise ExportError(f"{where}: deviations is not a list")
        for deviation in row["deviations"]:
            if not isinstance(deviation, dict) or sorted(deviation) != sorted(_DEVIATION_KEYS):
                raise ExportError(f"{where}: a deviation does not have the schema's keys")


def _empty(value: object) -> bool:
    """A served_model that is missing, null or blank."""
    return value is None or not str(value).strip()


def _calls(data: bytes, path: Path) -> tuple[dict, dict]:
    """(calls, tokens and usd; served model counts per call and model ids) of one run's calls.jsonl."""
    calls = input_tokens = output_tokens = 0
    usd = Decimal(0)
    served: Counter[str] = Counter()  # calls per served_model value
    model_ids: set[str] = set()
    unserved = 0  # calls whose served_model is empty or missing
    for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        call = _json(line, f"{path} line {number}")
        try:
            usd += Decimal(call["usd"])
            input_tokens += int(call["input_tokens"])
            output_tokens += int(call["output_tokens"])
            value = call.get("served_model")
            if _empty(value):
                unserved += 1
            else:
                served[str(value)] += 1
            if not _empty(call.get("model_id")):
                model_ids.add(str(call["model_id"]))
        except (KeyError, TypeError, ValueError, InvalidOperation, AttributeError):
            raise ExportError(f"{path} line {number}: not a call with usd, tokens and models") from None
        calls += 1
    return (
        {"calls": calls, "input_tokens": input_tokens, "output_tokens": output_tokens, "usd": format(usd, "f")},
        {
            "calls": calls,
            "calls_by_served_model": dict(sorted(served.items())),
            "calls_without_served_model": unserved,
            "served_models": sorted(served),
            "model_ids": sorted(model_ids),
        },
    )


def _check_attempt(attempt: Mapping, record: Mapping, run_id: str, spec: SegmentSpec,
                   v1: Mapping[Cell, tuple[int, str]]) -> Cell:
    cell = attempt.get("cell")
    if record.get("run_id") != run_id:
        raise ExportError(f"{spec.name} cell {cell}: record run_id {record.get('run_id')!r} is not its directory {run_id}")
    if attempt.get("run_record_sha256") != _record_digest(record):
        raise ExportError(f"{spec.name} ledger.jsonl: cell {cell} run_record_sha256 differs from the record's digest")
    for field in ("status", "outcome_code"):
        if attempt.get(field) != record.get(field):
            raise ExportError(f"{spec.name} ledger.jsonl: cell {cell} {field} differs from the record")
    for field in ("seed", "capability"):
        if attempt.get(field) != record.get(field):
            raise ExportError(f"{spec.name} ledger.jsonl: cell {cell} {field} differs from the record")
    expected = f"c{record['capability']:02d}/{record['task_kind']}/{record['seed']}"
    if cell != expected:
        raise ExportError(f"{spec.name} ledger.jsonl: cell {cell!r} but its record {run_id} is {expected}")
    key = (record["task_id"], record["seed"])
    if key not in v1:
        raise ExportError(f"{spec.name} cell {cell}: {key} is not a cell of v1's run")
    if v1[key] != (record["capability"], record["task_kind"]):
        raise ExportError(f"{spec.name} cell {cell}: capability or task kind differ from v1's cell {key}")
    return key


def collect_segment(source: Path, spec: SegmentSpec, v1: Mapping[Cell, tuple[int, str]], *,
                    allow_partial: bool = False) -> Collected:
    """Every check for one segment; raises ``ExportError`` (also for malformed input)."""
    try:
        return _collect_segment(source, spec, v1, allow_partial)
    except (KeyError, TypeError, AttributeError, IndexError, UnicodeDecodeError) as error:
        raise ExportError(f"{spec.name}: malformed input: {error!r}") from None


def _collect_segment(source: Path, spec: SegmentSpec, v1: Mapping[Cell, tuple[int, str]],
                     allow_partial: bool) -> Collected:
    segment = source / spec.name
    raw = segment / "raw"
    notes = _source_notes(source)
    note_2 = _read(source / NOTE_2_FILE).decode("utf-8")
    files = {
        "run_info.json": segment / "run_info.json",
        "physics_lock.json": raw / "physics_lock.json",
        "ledger.jsonl": raw / "ledger.jsonl",
    }
    blobs = {name: _read(path) for name, path in files.items()}
    run_info = _json(blobs["run_info.json"], f"{spec.name} run_info.json")
    marker = _json(blobs["physics_lock.json"], f"{spec.name} physics_lock.json")
    header, attempts = _parse_ledger(blobs["ledger.jsonl"], spec)
    _check_run_info(run_info, marker, header, spec, notes, note_2)
    finished = segment_finished(source, spec.name)
    if finished is None and not allow_partial:
        raise ExportError(f"{spec.name}: no finish marker (DONE, or 'driver: {spec.name} matrix complete' in driver.log)")

    out = {name: (blobs[name], str(files[name])) for name in files}
    by_cell: dict[Cell, list[tuple[int, str]]] = {}
    run_ids: set[str] = set()
    costs: dict[str, dict] = {}
    models: dict[str, dict] = {}
    for attempt in attempts:
        recorded = Path(attempt["run_record"])
        run_id = recorded.parent.name
        if recorded.name != "record.json" or recorded.parent.parent.name != "runs":
            raise ExportError(f"{spec.name}: attempt {attempt.get('cell')}: run_record {recorded} is not a runs/<id>/record.json")
        if run_id in run_ids:
            raise ExportError(f"{spec.name}: run {run_id} has two ledger attempts")
        run_ids.add(run_id)
        run_dir = raw / "runs" / run_id
        data = _read(run_dir / "record.json")
        record = _json(data, str(run_dir / "record.json"))
        key = _check_attempt(attempt, record, run_id, spec, v1)
        by_cell.setdefault(key, []).append((int(attempt["attempt"]), run_id))
        out[f"records/{run_id}.json"] = (data, str(run_dir / "record.json"))
        lock_path = run_dir / "evidence/pipeline/physics_lock.jsonl"
        if lock_path.is_file():
            lock_data = _read(lock_path)
            _check_lock_rows(lock_data, run_id, lock_path)
            out[f"physics_lock/{run_id}.jsonl"] = (lock_data, str(lock_path))
        cost, model = _calls(_read(run_dir / "evidence/pipeline/calls.jsonl"), run_dir / "evidence/pipeline/calls.jsonl")
        costs[run_id], models[run_id] = cost, model
    stray = sorted(p.name for p in (raw / "runs").iterdir() if p.name not in run_ids)
    if stray and not allow_partial:
        raise ExportError(f"{spec.name}: raw/runs holds runs the ledger does not list: {', '.join(stray)}")
    extra = sorted(set(by_cell) - set(v1))
    missing = sorted(set(v1) - set(by_cell))
    if extra or (missing and not allow_partial):
        raise ExportError(f"{spec.name}: cells differ from v1's (missing {len(missing)}, extra {extra})")
    retries = {}
    for key, tries in sorted(by_cell.items()):
        numbers = sorted(n for n, _ in tries)
        if numbers != list(range(1, len(tries) + 1)):
            raise ExportError(f"{spec.name}: cell {key} has attempt numbers {numbers}")
        if len(tries) > 1:
            retries[f"{key[0]}/{key[1]}"] = [run_id for _, run_id in sorted(tries)]
    out["calls_cost.json"] = (
        (json.dumps({"schema": CALLS_COST_SCHEMA, "segment": spec.name, "runs": costs}, indent=2, sort_keys=True) + "\n")
        .encode("utf-8"),
        f"computed: sum over {raw}/runs/<run_id>/evidence/pipeline/calls.jsonl",
    )
    out["models.json"] = (
        (json.dumps({"schema": MODELS_SCHEMA, "segment": spec.name, "runs": models}, indent=2, sort_keys=True) + "\n")
        .encode("utf-8"),
        f"computed: served_model and model_id of {raw}/runs/<run_id>/evidence/pipeline/calls.jsonl",
    )
    info = {
        "partial": finished is None or bool(missing),
        "finished_marker": finished,
        "cells": len(by_cell),
        "attempts": len(attempts),
        "retries": retries,
        "runtime_lock_sha256": spec.runtime_lock_sha256,
        "code_head_run_info": spec.run_info_head,
        "code_head_cells_ran_on": spec.later_head,
        "branch_cells_ran_on": spec.later_branch,  # EXECUTION-NOTE-C-2.md, which supersedes run_info's heads
        "branch_run_info": run_info["branch"],  # as run_info.json recorded it, before that note
    }
    return Collected(files=out, info=info, notes=notes, markers=_source_markers(source))


def collect(source: Path, root: Path, segments: tuple[str, ...], *, allow_partial: bool = False) -> dict[str, Collected]:
    """The checked export of ``segments``; v1's cells come from ``root``/data/<segment>/."""
    return {name: collect_segment(source, SPECS[name], v1_cells(root, SPECS[name]), allow_partial=allow_partial)
            for name in segments}


def provenance(collected: Mapping[str, Collected], previous: Mapping | None) -> dict:
    """``provenance.json``: the earlier file's segments, replaced by those just exported. ``final`` is true only
    when this export held both segments, both complete (one ``--segment both`` run): exports of one segment each,
    one after the other, never make it final."""
    segments = dict((previous or {}).get("segments", {}))
    for name, c in collected.items():
        segments[name] = c.info
    some = next(iter(collected.values()))
    return {
        "schema": PROVENANCE_SCHEMA,
        "registration": {"file": REGISTRATION_FILE, "sha256": REGISTRATION_SHA256},
        "execution_notes": some.notes,
        "markers": some.markers,
        "segments": dict(sorted(segments.items())),
        "final": set(collected) == set(SEGMENTS) and all(not c.info["partial"] for c in collected.values()),
    }


def write(root: Path, source: Path, collected: Mapping[str, Collected]) -> None:
    out_root = root / OUT_DIR
    manifest = root / "data/MANIFEST.json"
    previous_path = out_root / "provenance.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.is_file() else None
    for name, c in collected.items():
        spec = SPECS[name]
        extra = {
            "execution_note_sha256": c.notes,
            "code_head_cells_ran_on": spec.later_head,
            "code_branch_cells_ran_on": spec.later_branch,
            "code_head_run_info": spec.run_info_head,
        }
        for rel, (data, original) in c.files.items():
            path = out_root / name / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            add_entry(manifest, path, repo=REPO_SLUG, ref=spec.later_head, original_path=original,
                      extra=extra if "/" not in rel else None)
    previous_path.parent.mkdir(parents=True, exist_ok=True)
    previous_path.write_text(json.dumps(provenance(collected, previous), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    add_entry(manifest, previous_path, repo=REPO_SLUG, ref=f"WP7-v1 {REGISTRATION_SHA256[:8]}", original_path=str(source),
              extra={"note": "computed by analysis.export_wp7_locked: execution notes, markers, finish markers"})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--segment", choices=("stage31", "site", "both"), default="both")
    parser.add_argument("--allow-partial", action="store_true",
                        help="export a segment that is not finished (pipeline test only; never commit the output)")
    args = parser.parse_args(argv)
    segments = SEGMENTS if args.segment == "both" else (args.segment,)
    try:
        collected = collect(args.source, args.root, segments, allow_partial=args.allow_partial)
    except ExportError as error:
        print(f"export_wp7_locked: {error}", file=sys.stderr)
        return 1
    write(args.root, args.source, collected)
    for name, c in collected.items():
        if c.info["retries"]:
            print(f"export_wp7_locked: {name}: {len(c.info['retries'])} cells with several attempts", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
