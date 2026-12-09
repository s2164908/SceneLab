"""One-off exporter: the WP17 (v4-2) run results, as a field-filtered summary, into ``data/v4/wp17_s58/``.

The 14 new wordings (site tasks s5 and s8, wordings W4-W10) are sealed, so nothing here is a byte copy: the cold
store (``/mnt/cold/scenelab-isarc27/v4/wp17-s58`` by default, read only) is read through an explicit field
whitelist and only the whitelisted values are written. Anything else in a record, a ledger row or a call (the
free-text ``reason``, ``task``, ``compile.samples``, ``compile.tie_points``, ``selection.failure``, every
``verification``, the scene and goal content, the evidence files, the prompt and request hashes) is never copied
and never printed, and the error messages name a field, an id or a count, never a value. The sealed log
directory, the registration's task JSON files and the wordings text are never opened: the wordings file is only
hashed.

* ``runs.json``: one row per run, sorted by ``task_id`` and ``seed``: from ``raw/runs/<run_id>/record.json`` the
  scalars ``run_id``, ``task_id``, ``seed``, ``capability``, ``task_kind``, ``matrix``, ``status``,
  ``outcome_code``, ``model_configuration``, ``memory_enabled``, ``schema_version``, ``goal_sha256``, the cost
  counters (``cost`` and ``compile.cost``: ``calls``, ``input_tokens``, ``output_tokens``, ``turns``, ``usd``),
  ``selection.{passed, execution_index, replay_index, candidate_id}``, whether ``compile`` exists (``has_compile``),
  the lengths of ``candidates``,
  ``executions`` and ``retries``, the largest candidate ``round``, ``wall_s`` and ``worker_wait_s``; from
  ``raw/ledger.jsonl`` the attempt's ``type``, ``attempt``, ``capability``, ``seed``, ``status``,
  ``outcome_code``, ``run_record_sha256``, ``started_at`` and ``ended_at`` (the run id is the directory of its
  ``run_record`` path); from the run's one ``calls.jsonl`` the sums of ``input_tokens``, ``output_tokens``,
  ``usd`` and the call counts per ``role`` (read fields: ``role``, ``model_id``, ``served_model``,
  ``input_tokens``, ``output_tokens``, ``usd``, ``outcome``, ``attempts``, ``usage_known``).
* ``provenance.json``: the ledger header as it is, the whitelisted ``run_info.json`` fields (``command`` and
  ``validate_only`` are dropped, as is any kept string over 300 characters), the sha256 of ``run_info.json``,
  ``DONE``, the ``ERROR.*`` driver marker, the wordings file and every ``record.json`` read, cost totals and
  the checks' counts.

Before writing anything it checks, and raises ``ExportError`` otherwise: the ledger's sha256 is the pinned one;
its attempts are exactly one per run, with the run ids of ``raw/runs`` (no stray directory); the (task id, seed)
set of the records is the design's 14 task ids x seeds 11, 22, 33; each attempt agrees with its record (run id,
capability, seed, status, outcome code, ``run_record_sha256`` = sha256 of the record's compact sorted JSON, as
``RunRecord.sha256`` and ``export_site_runs._record_digest``); 39 runs passed and 3 failed, every failure
``MODEL_REFUSAL``; the ``calls.jsonl`` cost totals US$0.653952 (Lane C's number); ``DONE`` exists and is not
before the last attempt ended; the only ``ERROR.*`` marker is the known one; the wordings file's sha256 is the one
``run_info.json`` records; and every written string is an id, a sha, an ISO time, a known enum, a decimal or a
short whitelisted metadata value (``check_shape``). Both files are registered in ``data/MANIFEST.json``.
Deterministic (no run time is written); not part of ``make_all``.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/wp17-s58")
WORDINGS_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration/WP17-wordings-v2/WP17-wordings-v2.md")
OUTPUT_DIR: Final = "data/v4/wp17_s58"
RUNS_FILE: Final = "runs.json"
PROVENANCE_FILE: Final = "provenance.json"
RUNS_SCHEMA: Final = "isarc27-wp17-s58-runs/v1"
PROVENANCE_SCHEMA: Final = "isarc27-wp17-s58-provenance/v1"
WORDINGS_NAME: Final = "WP17-wordings-v2.md"
MAX_STRING: Final = 300

# The whitelists (see the module docstring); nothing outside them is ever copied.
RECORD_SCALARS: Final = (
    "run_id", "task_id", "seed", "capability", "task_kind", "matrix", "status", "outcome_code",
    "model_configuration", "memory_enabled", "schema_version", "goal_sha256",
)
COST_FIELDS: Final = ("calls", "input_tokens", "output_tokens", "turns", "usd")
SELECTION_FIELDS: Final = ("passed", "execution_index", "replay_index", "candidate_id")
LEDGER_FIELDS: Final = (
    "type", "attempt", "capability", "seed", "status", "outcome_code", "run_record_sha256", "started_at", "ended_at",
)
CALLS_FIELDS: Final = (
    "role", "model_id", "served_model", "input_tokens", "output_tokens", "usd", "outcome", "attempts", "usage_known",
)
RUN_INFO_KEYS: Final = (
    "git_head", "branch", "checkout", "model_configuration", "physics_lock", "registration", "runtime_lock_sha256",
    "schema", "sealed_logging", "template", "tools", "budget_clearance", "written_at",
)
RUN_INFO_MAPS: Final = ("registration", "tools")  # name -> sha256
CALLS_NAME: Final = "calls.jsonl"

STATUSES: Final = ("passed", "failed")
OUTCOME_CODES: Final = ("SAFE_STOP_CLIFF", "SAFE_STOP_PROTECTED_ACTOR", "MODEL_REFUSAL")

_SHA: Final = r"[0-9a-f]{64}"
_ISO: Final = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})"
_META: Final = r"[\w \-.,:;=+()$<>/*§@#]{1,%d}" % MAX_STRING
_KEY: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,79}")
_FILE_KEY: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,79}")
RUN_ID_RE: Final = re.compile(r"[a-z0-9]+-[0-9a-f]{8,40}")
TASK_ID_RE: Final = re.compile(r"i27-s\d{1,2}-w\d{1,2}")
DECIMAL_RE: Final = re.compile(r"\d+(\.\d+)?")


class ExportError(ValueError):
    """The cold store does not hold a complete, consistent and filterable WP17 run."""


@dataclass(frozen=True)
class Pins:
    """What the brief and Lane C fix in advance (overridable by the tests, which build a synthetic store)."""

    ledger_sha256: str = "095a4489b1a305595fb581fe851eef9d3443315aac77868dea2b0f0b8a6df3ff"
    task_ids: tuple[str, ...] = tuple(f"i27-s{cap}-w{w}" for cap in (5, 8) for w in range(4, 11))
    seeds: tuple[int, ...] = (11, 22, 33)
    passed: int = 39
    failed: int = 3
    failure_codes: tuple[str, ...] = ("MODEL_REFUSAL",)
    calls_usd: str = "0.653952"  # Lane C: the total of all calls.jsonl
    error_markers: tuple[str, ...] = ("ERROR.2026-11-07T03-32",)


PINS: Final = Pins()


# ---------- reading ----------


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record_digest(record: Mapping) -> str:
    """The ledger's ``run_record_sha256``: sha256 of the record as compact JSON with sorted keys."""
    return _sha256(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def _describe(value: object) -> str:
    """Type and size of a value, never the value (it may be free text)."""
    if isinstance(value, str):
        return f"str of {len(value)} characters"
    if isinstance(value, (list, dict)):
        return f"{type(value).__name__} of {len(value)}"
    return type(value).__name__


def _read(path: Path) -> bytes:
    """The bytes of a file of the run directory; the sealed log directory is never read."""
    if "sealed" in path.resolve().parts:
        raise ExportError(f"refusing to read under a sealed directory: {path.name}")
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


def _json(data: bytes, what: str) -> object:
    try:
        return json.loads(data)
    except ValueError as error:
        raise ExportError(f"{what}: not JSON ({type(error).__name__})") from None


# ---------- value checks (a value is validated by its shape, then copied) ----------


def _int(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ExportError(f"{what}: expected a non-negative integer, got {_describe(value)}")
    return value


def _real(value: object, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value < 0:
        raise ExportError(f"{what}: expected a non-negative number, got {_describe(value)}")
    return value


def _bool(value: object, what: str) -> bool:
    if not isinstance(value, bool):
        raise ExportError(f"{what}: expected a bool, got {_describe(value)}")
    return value


def _match(value: object, pattern: str | re.Pattern, what: str) -> str:
    if not isinstance(value, str) or len(value) > MAX_STRING or not re.fullmatch(pattern, value):
        raise ExportError(f"{what}: unexpected shape ({_describe(value)})")
    return value


def _enum(value: object, allowed: Sequence[str], what: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ExportError(f"{what}: not one of the {len(allowed)} known values ({_describe(value)})")
    return value


def _decimal(value: object, what: str) -> Decimal:
    _match(value, DECIMAL_RE, what)
    try:
        return Decimal(value)
    except InvalidOperation:
        raise ExportError(f"{what}: not a decimal") from None


def _decimal_str(value: object, what: str) -> str:
    _decimal(value, what)
    return value  # type: ignore[return-value]


def _cost(value: object, what: str) -> dict:
    if not isinstance(value, Mapping):
        raise ExportError(f"{what}: expected an object, got {_describe(value)}")
    missing = [f for f in COST_FIELDS if f not in value]
    if missing:
        raise ExportError(f"{what}: no {missing}")
    out = {f: _int(value[f], f"{what}.{f}") for f in COST_FIELDS if f != "usd"}
    out["usd"] = _decimal_str(value["usd"], f"{what}.usd")
    return out


def _list_len(value: object, what: str) -> list:
    if not isinstance(value, list):
        raise ExportError(f"{what}: expected a list, got {_describe(value)}")
    return value


def filter_record(record: Mapping) -> dict:
    """The whitelisted fields of one ``record.json`` (nothing else is read out of it)."""
    absent = [f for f in (*RECORD_SCALARS, "cost", "compile", "selection", "candidates", "executions", "retries",
                          "wall_s", "worker_wait_s") if f not in record]
    if absent:
        raise ExportError(f"record: no {absent}")
    run_id = _match(record["run_id"], RUN_ID_RE, "record run_id")
    what = f"record {run_id}"
    row: dict = {
        "run_id": run_id,
        "task_id": _match(record["task_id"], TASK_ID_RE, f"{what} task_id"),
        "seed": _int(record["seed"], f"{what} seed"),
        "capability": _int(record["capability"], f"{what} capability"),
        "task_kind": _match(record["task_kind"], r"W\d{1,2}", f"{what} task_kind"),
        "matrix": _enum(record["matrix"], ("site",), f"{what} matrix"),
        "status": _enum(record["status"], STATUSES, f"{what} status"),
        "outcome_code": _enum(record["outcome_code"], OUTCOME_CODES, f"{what} outcome_code"),
        "model_configuration": _match(record["model_configuration"], r"[a-z0-9]+(-[a-z0-9]+)*",
                                      f"{what} model_configuration"),
        "memory_enabled": _bool(record["memory_enabled"], f"{what} memory_enabled"),
        "schema_version": _match(record["schema_version"], r"[a-z0-9]+-run/v\d+", f"{what} schema_version"),
        "goal_sha256": (
            None if record["goal_sha256"] is None else _match(record["goal_sha256"], _SHA, f"{what} goal_sha256")
        ),  # null for a run that declined before it had a goal
        "cost": _cost(record["cost"], f"{what} cost"),
    }
    compiled = record["compile"]
    if compiled is not None and not isinstance(compiled, Mapping):
        raise ExportError(f"{what} compile: expected an object or null, got {_describe(compiled)}")
    compile_cost = None if compiled is None else compiled.get("cost")
    row["has_compile"] = compiled is not None  # a refusal that ends before the compile step has no compile object
    row["compile_cost"] = None if compile_cost is None else _cost(compile_cost, f"{what} compile.cost")
    selection = record["selection"]
    if selection is None:
        row["selection"] = None
    elif isinstance(selection, Mapping) and all(f in selection for f in SELECTION_FIELDS):
        row["selection"] = {
            "passed": _bool(selection["passed"], f"{what} selection.passed"),
            "execution_index": _int(selection["execution_index"], f"{what} selection.execution_index"),
            "replay_index": _int(selection["replay_index"], f"{what} selection.replay_index"),
            "candidate_id": _match(selection["candidate_id"], r"[a-z]+-[0-9a-f]{4,64}",
                                   f"{what} selection.candidate_id"),
        }
    else:
        raise ExportError(f"{what} selection: expected null or an object with {list(SELECTION_FIELDS)}")
    candidates = _list_len(record["candidates"], f"{what} candidates")
    rounds = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping) or "round" not in candidate:
            raise ExportError(f"{what} candidates: an element has no round")
        rounds.append(_int(candidate["round"], f"{what} candidate round"))
    row["n_candidates"] = len(candidates)
    row["max_round"] = max(rounds) if rounds else None
    row["n_executions"] = len(_list_len(record["executions"], f"{what} executions"))
    row["n_retries"] = len(_list_len(record["retries"], f"{what} retries"))
    row["wall_s"] = _real(record["wall_s"], f"{what} wall_s")
    row["worker_wait_s"] = _real(record["worker_wait_s"], f"{what} worker_wait_s")
    return row


def _run_id_of(run_record: object, what: str) -> str:
    """The run id: the directory of the ledger's ``run_record`` path (``.../runs/<run_id>/record.json``)."""
    if not isinstance(run_record, str) or len(run_record) > 400:
        raise ExportError(f"{what}: run_record is not a path ({_describe(run_record)})")
    path = PurePosixPath(run_record)
    if path.name != "record.json" or path.parent.parent.name != "runs":
        raise ExportError(f"{what}: run_record is not .../runs/<run_id>/record.json")
    return _match(path.parent.name, RUN_ID_RE, f"{what} run id")


def parse_ledger(raw: bytes) -> tuple[dict, dict[str, dict]]:
    """(header as it is, run id -> the attempt's whitelisted fields). Exactly one attempt per run."""
    rows = []
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        entry = _json(line.encode("utf-8"), f"ledger.jsonl line {number}")
        if not isinstance(entry, dict):
            raise ExportError(f"ledger.jsonl line {number}: not an object")
        rows.append(entry)
    headers = [r for r in rows if r.get("type") == "header"]
    if len(headers) != 1 or rows[0] is not headers[0]:
        raise ExportError(f"ledger.jsonl: {len(headers)} header rows (or the header is not the first row)")
    attempts: dict[str, dict] = {}
    for number, entry in enumerate(rows[1:], 2):
        what = f"ledger.jsonl line {number}"
        if entry.get("type") != "attempt":
            raise ExportError(f"{what}: neither the header nor an attempt")
        absent = [f for f in (*LEDGER_FIELDS, "run_record") if f not in entry]
        if absent:
            raise ExportError(f"{what}: no {absent}")
        run_id = _run_id_of(entry["run_record"], what)
        if run_id in attempts:
            raise ExportError(f"ledger.jsonl: run {run_id} has more than one attempt (a retry)")
        attempts[run_id] = {
            "type": "attempt",
            "attempt": _int(entry["attempt"], f"{what} attempt"),
            "capability": _int(entry["capability"], f"{what} capability"),
            "seed": _int(entry["seed"], f"{what} seed"),
            "status": _enum(entry["status"], STATUSES, f"{what} status"),
            "outcome_code": _enum(entry["outcome_code"], OUTCOME_CODES, f"{what} outcome_code"),
            "run_record_sha256": _match(entry["run_record_sha256"], _SHA, f"{what} run_record_sha256"),
            "started_at": _match(entry["started_at"], _ISO, f"{what} started_at"),
            "ended_at": _match(entry["ended_at"], _ISO, f"{what} ended_at"),
        }
    if not attempts:
        raise ExportError("ledger.jsonl: no attempts")
    return headers[0], attempts


def read_calls(run_dir: Path, run_id: str) -> list[dict]:
    """The whitelisted fields of the calls of one run: its one ``calls.jsonl`` (found by name, nothing else of the
    evidence is opened), which must be a regular file inside the run directory."""
    found = sorted(run_dir.rglob(CALLS_NAME))
    if len(found) != 1:
        raise ExportError(f"run {run_id}: {len(found)} {CALLS_NAME} files, expected 1")
    path = found[0]
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(run_dir.resolve()):
        raise ExportError(f"run {run_id}: {CALLS_NAME} is not a regular file inside the run directory")
    calls = []
    for number, line in enumerate(_read(path).decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        entry = _json(line.encode("utf-8"), f"run {run_id} {CALLS_NAME} line {number}")
        absent = [f for f in CALLS_FIELDS if not isinstance(entry, dict) or f not in entry]
        if absent:
            raise ExportError(f"run {run_id} {CALLS_NAME} line {number}: no {absent}")
        what = f"run {run_id} {CALLS_NAME} line {number}"
        calls.append({
            "role": _match(entry["role"], r"[a-z_]{1,40}", f"{what} role"),
            "model_id": _match(entry["model_id"], r"[A-Za-z0-9._:/\-]{1,80}", f"{what} model_id"),
            "served_model": _match(entry["served_model"], r"[A-Za-z0-9._:/\-]{1,80}", f"{what} served_model"),
            "input_tokens": _int(entry["input_tokens"], f"{what} input_tokens"),
            "output_tokens": _int(entry["output_tokens"], f"{what} output_tokens"),
            "usd": _decimal_str(entry["usd"], f"{what} usd"),
            "outcome": _match(entry["outcome"], r"[a-z_]{1,40}", f"{what} outcome"),
            "attempts": _int(entry["attempts"], f"{what} attempts"),
            "usage_known": _bool(entry["usage_known"], f"{what} usage_known"),
        })
    return calls


def _dec(value: Decimal) -> str:
    return format(value, "f")


def run_calls(calls: Sequence[Mapping]) -> dict:
    """The per-run sums of the calls (counts per role are the only grouping kept)."""
    return {
        "n": len(calls),
        "input_tokens": sum(c["input_tokens"] for c in calls),
        "output_tokens": sum(c["output_tokens"] for c in calls),
        "usd": _dec(sum((Decimal(c["usd"]) for c in calls), Decimal(0))),
        "roles": dict(sorted(Counter(c["role"] for c in calls).items())),
    }


def calls_totals(per_run: Mapping[str, Sequence[Mapping]]) -> dict:
    """The totals over all calls, for ``provenance.json``."""
    calls = [c for run_id in sorted(per_run) for c in per_run[run_id]]
    by_role: dict[str, dict] = {}
    for role in sorted({c["role"] for c in calls}):
        mine = [c for c in calls if c["role"] == role]
        by_role[role] = {"n": len(mine), "usd": _dec(sum((Decimal(c["usd"]) for c in mine), Decimal(0)))}
    return {
        "n": len(calls),
        "input_tokens": sum(c["input_tokens"] for c in calls),
        "output_tokens": sum(c["output_tokens"] for c in calls),
        "usd": _dec(sum((Decimal(c["usd"]) for c in calls), Decimal(0))),
        "usage_known": sum(c["usage_known"] for c in calls),
        "attempts": sum(c["attempts"] for c in calls),
        "by_role": by_role,
        "by_outcome": dict(sorted(Counter(c["outcome"] for c in calls).items())),
        "by_model_id": dict(sorted(Counter(c["model_id"] for c in calls).items())),
        "by_served_model": dict(sorted(Counter(c["served_model"] for c in calls).items())),
    }


# ---------- run_info, markers ----------


def filter_run_info(run_info: object) -> tuple[dict, list[str]]:
    """(the whitelisted fields, the names of the dropped ones). Every key off the whitelist is dropped, ``command``
    always (it can carry a remark; no test of its content is made); a kept string over ``MAX_STRING`` characters is
    dropped too."""
    if not isinstance(run_info, Mapping):
        raise ExportError("run_info.json: not an object")
    absent = [k for k in RUN_INFO_KEYS if k not in run_info]
    if absent:
        raise ExportError(f"run_info.json: no {absent}")
    kept: dict = {}
    dropped = sorted(k for k in run_info if k not in RUN_INFO_KEYS)
    for key in RUN_INFO_KEYS:
        value = run_info[key]
        if isinstance(value, str) and len(value) > MAX_STRING:
            dropped.append(key)
        elif key in RUN_INFO_MAPS:
            if not isinstance(value, Mapping) or not value:
                raise ExportError(f"run_info.json {key}: expected a non-empty object")
            kept[key] = {
                _match(k, _FILE_KEY, f"run_info.json {key} name"): _match(v, _SHA, f"run_info.json {key} sha256")
                for k, v in sorted(value.items())
            }
        elif key == "physics_lock":
            kept[key] = _bool(value, "run_info.json physics_lock")
        elif key == "git_head":
            kept[key] = _match(value, r"[0-9a-f]{40}", "run_info.json git_head")
        elif key == "runtime_lock_sha256":
            kept[key] = _match(value, _SHA, "run_info.json runtime_lock_sha256")
        elif key == "model_configuration":
            kept[key] = _match(value, r"[a-z0-9]+(-[a-z0-9]+)*", "run_info.json model_configuration")
        elif key == "written_at":
            kept[key] = _match(value, _ISO, "run_info.json written_at")
        elif key == "schema":
            kept[key] = _match(value, r"[a-z0-9]+(-[a-z0-9]+)*/v\d+", "run_info.json schema")
        else:  # branch, checkout, sealed_logging, template, budget_clearance: metadata strings
            kept[key] = _match(value, _META, f"run_info.json {key}")
    return kept, sorted(set(dropped))


def read_markers(source: Path, pins: Pins, last_ended: datetime) -> dict:
    """``DONE`` and the ``ERROR.*`` driver markers: sha256, size and (their text is a time / a short code) text."""
    done_raw = _read(source / "DONE")
    done_text = done_raw.decode("utf-8").strip()
    _match(done_text, _ISO, "DONE")
    if datetime.fromisoformat(done_text) < last_ended:
        raise ExportError("DONE: written before the last attempt ended")
    names = sorted(p.name for p in source.iterdir() if p.name.startswith("ERROR"))
    if names != sorted(pins.error_markers):
        raise ExportError(f"ERROR markers: {len(names)} found, expected the {len(pins.error_markers)} known")
    errors = []
    for name in names:
        data = _read(source / name)
        text = data.decode("utf-8").strip()
        _match(text, r"cell-\d{3} [a-z]+", f"{name} text")
        errors.append({"name": name, "bytes": len(data), "sha256": _sha256(data), "text": text})
    return {
        "done": {"bytes": len(done_raw), "sha256": _sha256(done_raw), "text": done_text},
        "errors": errors,
        "done_not_before_last_attempt": True,
    }


# ---------- the shape check ----------

# JSON path (list indices are "#") -> the pattern its string value must fully match. Every dict key must match
# ``_KEY``; a string without a rule, over MAX_STRING characters or not matching its rule is an error (default deny).
_ID_RULES: Final = {
    "run_id": RUN_ID_RE.pattern,
    "task_id": TASK_ID_RE.pattern,
}
_ATTEMPT_RULES: Final = {
    "type": "attempt",
    "status": "passed|failed",
    "outcome_code": "|".join(OUTCOME_CODES),
    "run_record_sha256": _SHA,
    "started_at": _ISO,
    "ended_at": _ISO,
}
_COST_RULES: Final = {"usd": DECIMAL_RE.pattern}
SHAPE_RULES: Final[dict[str, str]] = {
    # runs.json
    "schema": f"{re.escape(RUNS_SCHEMA)}|{re.escape(PROVENANCE_SCHEMA)}",
    "ledger_sha256": _SHA,
    "runs.#.run_id": _ID_RULES["run_id"],
    "runs.#.task_id": _ID_RULES["task_id"],
    "runs.#.task_kind": r"W\d{1,2}",
    "runs.#.matrix": "site",
    "runs.#.status": "passed|failed",
    "runs.#.outcome_code": "|".join(OUTCOME_CODES),
    "runs.#.model_configuration": r"[a-z0-9]+(-[a-z0-9]+)*",
    "runs.#.schema_version": r"[a-z0-9]+-run/v\d+",
    "runs.#.goal_sha256": _SHA,
    "runs.#.cost.usd": _COST_RULES["usd"],
    "runs.#.compile_cost.usd": _COST_RULES["usd"],
    "runs.#.selection.candidate_id": r"[a-z]+-[0-9a-f]{4,64}",
    **{f"runs.#.ledger_attempt.{k}": v for k, v in _ATTEMPT_RULES.items()},
    "runs.#.calls.usd": _COST_RULES["usd"],
    # provenance.json
    "ledger.sha256": _SHA,
    "ledger.header.at": _ISO,
    "ledger.header.created_at": _ISO,
    "ledger.header.type": "header",
    "ledger.header.schema_version": r"[A-Za-z0-9_.\-]+/v\d+",
    "ledger.header.frozen.matrix": "site",
    "ledger.header.frozen.model_configuration": r"[a-z0-9]+(-[a-z0-9]+)*",
    "ledger.header.frozen.*_sha256": _SHA,
    "ledger.header.frozen.prompt_hashes.*": _SHA,
    "ledger.first_started_at": _ISO,
    "ledger.last_ended_at": _ISO,
    "run_info.sha256": _SHA,
    "run_info.git_head": r"[0-9a-f]{40}",
    "run_info.runtime_lock_sha256": _SHA,
    "run_info.model_configuration": r"[a-z0-9]+(-[a-z0-9]+)*",
    "run_info.written_at": _ISO,
    "run_info.schema": r"[a-z0-9]+(-[a-z0-9]+)*/v\d+",
    "run_info.registration.*": _SHA,
    "run_info.tools.*": _SHA,
    **{f"run_info.{k}": _META for k in ("branch", "checkout", "sealed_logging", "template", "budget_clearance")},
    "run_info_dropped.#": r"[a-z_]{1,40}",
    "markers.done.sha256": _SHA,
    "markers.done.text": _ISO,
    "markers.errors.#.name": r"ERROR\.[0-9T\-]+",
    "markers.errors.#.sha256": _SHA,
    "markers.errors.#.text": r"cell-\d{3} [a-z]+",
    "wordings.sha256": _SHA,
    "wordings.run_info_sha256": _SHA,
    "record_files.#.run_id": _ID_RULES["run_id"],
    "record_files.#.file_sha256": _SHA,
    "record_files.#.record_sha256": _SHA,
    "calls.usd": _COST_RULES["usd"],
    "calls.by_role.*.usd": _COST_RULES["usd"],
    "cost.records_usd": _COST_RULES["usd"],
    "cost.calls_usd": _COST_RULES["usd"],
    "cost.difference_usd": r"-?\d+(\.\d+)?",
    "cost.calls_differ_from_record.#": RUN_ID_RE.pattern,
}


def check_shape(doc: object, rules: Mapping[str, str] = SHAPE_RULES) -> int:
    """Every string in ``doc`` is an id, a sha, an ISO time, a known enum, a decimal or a short whitelisted metadata
    value: it has a rule in ``rules`` and matches it, no string exceeds ``MAX_STRING`` characters and every dict key is
    a plain name. A rule is a JSON path with ``#`` for a list index and ``fnmatch`` wildcards otherwise: ``*`` matches
    any characters, dots included, so ``run_info.tools.*`` also covers nested paths (every wildcard rule has a sha or
    a decimal pattern). Returns the number of strings checked; raises ``ExportError`` (naming the path, never the
    value)."""
    count = 0

    def walk(value: object, path: tuple[str, ...]) -> None:
        nonlocal count
        where = ".".join(path) or "<root>"
        if isinstance(value, Mapping):
            for key, item in value.items():
                if not isinstance(key, str) or not _KEY.fullmatch(key):
                    raise ExportError(f"shape: {where} has a key that is not a plain name ({_describe(key)})")
                walk(item, (*path, key))
        elif isinstance(value, list):
            for item in value:
                walk(item, (*path, "#"))
        elif isinstance(value, str):
            count += 1
            if len(value) > MAX_STRING:
                raise ExportError(f"shape: {where} is a string of {len(value)} characters (limit {MAX_STRING})")
            rule = next((p for pattern, p in rules.items() if fnmatch.fnmatchcase(where, pattern)), None)
            if rule is None:
                raise ExportError(f"shape: {where} is a string without a rule")
            if not re.fullmatch(rule, value):
                raise ExportError(f"shape: {where} does not have the shape of its rule ({_describe(value)})")
        elif value is not None and not isinstance(value, (bool, int, float)):
            raise ExportError(f"shape: {where} is a {type(value).__name__}")

    walk(doc, ())
    return count


# ---------- collect ----------


def _expected_cells(pins: Pins) -> set[tuple[str, int]]:
    return {(task, seed) for task in pins.task_ids for seed in pins.seeds}


def collect(source: Path, wordings: Path, pins: Pins | None = None) -> tuple[dict, dict, str]:
    """(runs.json document, provenance.json document, git head), after every check; raises ``ExportError`` (also
    for malformed input). ``pins``: ``PINS`` unless a test gives its own."""
    try:
        return _collect(source, wordings, PINS if pins is None else pins)
    except ExportError:
        raise
    except (KeyError, TypeError, AttributeError, IndexError, ValueError) as error:
        raise ExportError(f"malformed input ({type(error).__name__} at export_wp17.py:{_line(error)})") from None


def _line(error: BaseException) -> int:
    """The line of the innermost frame of ``error`` (its message may hold a value, so only this is reported)."""
    tb = error.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    return 0 if tb is None else tb.tb_lineno


def _collect(source: Path, wordings: Path, pins: Pins) -> tuple[dict, dict, str]:
    ledger_raw = _read(source / "raw/ledger.jsonl")
    if _sha256(ledger_raw) != pins.ledger_sha256:
        raise ExportError("raw/ledger.jsonl: sha256 is not the pinned one")
    header, attempts = parse_ledger(ledger_raw)
    run_info_raw = _read(source / "run_info.json")
    run_info, dropped = filter_run_info(_json(run_info_raw, "run_info.json"))
    wordings_sha = _sha256(_read(wordings))  # hashed only: the wordings are sealed
    if run_info["registration"].get(WORDINGS_NAME) != wordings_sha:
        raise ExportError(f"{WORDINGS_NAME}: sha256 differs from the one run_info.json records")

    runs_dir = source / "raw/runs"
    on_disk = sorted(p.name for p in runs_dir.iterdir())
    if on_disk != sorted(attempts):
        stray, missing = sorted(set(on_disk) - set(attempts)), sorted(set(attempts) - set(on_disk))
        raise ExportError(f"raw/runs differs from the ledger's runs (stray {stray}, missing {missing})")

    rows, files, per_run_calls, calls_by_run = [], [], {}, {}
    for run_id in sorted(attempts):
        attempt = attempts[run_id]
        raw = _read(runs_dir / run_id / "record.json")
        record = _json(raw, f"record {run_id}")
        if not isinstance(record, Mapping):
            raise ExportError(f"record {run_id}: not an object")
        row = filter_record(record)
        if row["run_id"] != run_id:
            raise ExportError(f"record {run_id}: its run_id is not its directory")
        digest = _record_digest(record)
        if attempt["run_record_sha256"] != digest:
            raise ExportError(f"ledger.jsonl: run {run_id} run_record_sha256 differs from the record's digest")
        for field in ("capability", "seed", "status", "outcome_code"):
            if attempt[field] != row[field]:
                raise ExportError(f"ledger.jsonl: run {run_id} {field} differs from the record")
        calls = read_calls(runs_dir / run_id, run_id)
        calls_by_run[run_id] = calls
        row["ledger_attempt"] = attempt
        row["calls"] = run_calls(calls)
        rows.append(row)
        files.append({"run_id": run_id, "file_sha256": _sha256(raw), "record_sha256": digest})
    rows.sort(key=lambda r: (r["task_id"], r["seed"]))
    files.sort(key=lambda f: f["run_id"])

    cells = [(r["task_id"], r["seed"]) for r in rows]
    if len(set(cells)) != len(cells) or set(cells) != _expected_cells(pins):
        raise ExportError(
            f"the runs are not the design's {len(pins.task_ids)} task ids x seeds {list(pins.seeds)} once each "
            f"({len(cells)} runs, {len(set(cells))} distinct)"
        )
    for r in rows:
        if r["task_id"].split("-")[1] != f"s{r['capability']}" or r["task_id"].split("-")[2].upper() != r["task_kind"]:
            raise ExportError(f"run {r['run_id']}: task id, capability and task kind disagree")
        if r["ledger_attempt"]["attempt"] != 1:
            raise ExportError(f"run {r['run_id']}: ledger attempt number {r['ledger_attempt']['attempt']}, expected 1")
    status = Counter(r["status"] for r in rows)
    if (status["passed"], status["failed"]) != (pins.passed, pins.failed):
        raise ExportError(f"{status['passed']} passed and {status['failed']} failed, expected {pins.passed} and {pins.failed}")
    failure_codes = set(pins.failure_codes)
    bad = sorted({r["outcome_code"] for r in rows if r["status"] == "failed"} - failure_codes)
    mislabelled = sorted(r["run_id"] for r in rows if r["status"] == "passed" and r["outcome_code"] in failure_codes)
    if bad or mislabelled:
        raise ExportError(f"failure outcome codes {bad} are not among {sorted(failure_codes)}; "
                          f"{len(mislabelled)} passed runs carry a failure code")

    totals = calls_totals(calls_by_run)
    if Decimal(totals["usd"]) != Decimal(pins.calls_usd):
        raise ExportError(f"calls.jsonl cost total {totals['usd']} is not Lane C's {pins.calls_usd}")
    records_usd = sum((Decimal(r["cost"]["usd"]) for r in rows), Decimal(0))
    differ = sorted(r["run_id"] for r in rows if Decimal(r["calls"]["usd"]) != Decimal(r["cost"]["usd"]))

    last_ended = max(datetime.fromisoformat(a["ended_at"]) for a in attempts.values())
    markers = read_markers(source, pins, last_ended)
    started = min(attempts.values(), key=lambda a: datetime.fromisoformat(a["started_at"]))["started_at"]
    ended = max(attempts.values(), key=lambda a: datetime.fromisoformat(a["ended_at"]))["ended_at"]

    runs_doc = {"schema": RUNS_SCHEMA, "ledger_sha256": pins.ledger_sha256, "runs": rows}
    provenance = {
        "schema": PROVENANCE_SCHEMA,
        "ledger": {
            "sha256": pins.ledger_sha256,
            "header": header,
            "attempts": len(attempts),
            "attempt_numbers": dict(sorted(Counter(str(a["attempt"]) for a in attempts.values()).items())),
            "first_started_at": started,
            "last_ended_at": ended,
        },
        "run_info": {"sha256": _sha256(run_info_raw), **run_info},
        "run_info_dropped": dropped,
        "markers": markers,
        "wordings": {"sha256": wordings_sha, "run_info_sha256": run_info["registration"][WORDINGS_NAME]},
        "record_files": files,
        "outcomes": {
            "n": len(rows),
            "passed": status["passed"],
            "failed": status["failed"],
            "by_outcome_code": dict(sorted(Counter(r["outcome_code"] for r in rows).items())),
            "runs_with_retries": sum(bool(r["n_retries"]) for r in rows),
            "retries": sum(r["n_retries"] for r in rows),
        },
        "calls": totals,
        "cost": {
            "records_usd": _dec(records_usd),
            "calls_usd": totals["usd"],
            "difference_usd": _dec(Decimal(totals["usd"]) - records_usd),
            "calls_differ_from_record": differ,
        },
    }
    check_shape(runs_doc)
    check_shape(provenance)
    return runs_doc, provenance, run_info["git_head"]


def _dump(doc: object) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--wordings", type=Path, default=WORDINGS_DEFAULT, help="hashed only, never read as text")
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        runs_doc, provenance, git_head = collect(args.source, args.wordings)
    except ExportError as error:
        print(f"export_wp17: {error}", file=sys.stderr)
        return 1
    out = args.root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    manifest = args.root / "data/MANIFEST.json"
    extra = {"ledger_sha256": PINS.ledger_sha256, "filter": "analysis/export_wp17.py field whitelist (sealed wordings)"}
    for name, doc, original in (
        (RUNS_FILE, runs_doc, args.source / "raw/runs"),
        (PROVENANCE_FILE, provenance, args.source),
    ):
        path = out / name
        path.write_text(_dump(doc), encoding="utf-8", newline="\n")
        add_entry(manifest, path, repo=REPO_SLUG, ref=git_head, original_path=str(original), extra=extra)
    outcomes = provenance["outcomes"]
    print(f"export_wp17: {outcomes['n']} runs ({outcomes['passed']} passed, {outcomes['failed']} failed) -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
