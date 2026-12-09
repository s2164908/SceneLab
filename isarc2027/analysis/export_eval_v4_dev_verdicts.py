"""One-off exporter (A32; not registered): the full per-run verdicts of eval_v4 v1.0's dev run on the 108 old runs, through
a field whitelist, into ``data/v4/eval_v4_dev_v1_0/verdicts.json`` -- the input of the WP3 matrix of the old runs
(``analysis/wp3_old.py``, table V).  ``analysis/export_eval_v4_dev.py`` (A15) imports the same run and keeps only the edge
gaps; this one keeps the verdict fields and leaves that exporter and its two files as they are.

Read only, under ``--source`` (``/mnt/cold/scenelab-isarc27/eval_v4/dev/v1.0``): ``run_manifest.json`` and
``eval_v4_runs.csv`` (sha256 pinned, the same pins as A15), every per-run JSON under ``runs/`` (the manifest's sha256 each,
and the files on disk exactly the listed ones); under ``--wp10`` (``/mnt/cold/scenelab-isarc27/eval_v4/wp10/v1.0``, Lane
D's WP10 run of the same eval_v4 v1.0): ``RUNS.SHA256SUMS`` (sha256 pinned, ``c21ead0d...``) and the per-run JSONs it lists;
under ``--registration`` (``/mnt/cold/scenelab-isarc27/v4/registration``): ``eval_v4_check_ids_v2.json`` (sha256 pinned),
``WP3-analysis-v1.md`` (sha256 pinned) and ``WP3-analysis-DEVIATIONS.md`` (append-only: the pinned prefix through D12,
34745 bytes, sha256 13c5580c...; a later append does not fail the pin; the whole file's sha256 at export is stored);
under ``--root`` the old runs' records and readouts (``data/{stage31,site}``, read as ``analysis.review_v1`` reads them) and
the old runs' evidence directories (only whether ``telemetry/actors.csv`` exists, as ``export_wp10_verdicts`` does).
Never opened: any ``pm-sealed`` path, any ``key_sealed`` or ``key_pages`` file (a path with such a part is refused); nothing
is written under ``/mnt/cold``.

The whitelist (decided after looking at the key names of the run JSONs and the CSV header only): per (run_id, role,
exec_index), ``run_id``, ``task_id``, ``experiment``, ``execution.{role, index}``, ``overall``, ``layers.{scene,
execution, safety}``, ``scene.status``, ``execution_layer.status``, ``scene.infeasible.status`` (null when the scene was
not built), ``summary.counted_separately``, ``adjudication.verify_v3.{passed, run_status}``, ``failed_checks[*].check_id``
(ids only; ``layer`` is read to check an id against the registration and not written) and the sha256 of the file.  The
statuses and ``counted_separately`` are what WP3 deviation D10 reads (an ``overall`` of ``n/a`` is not evaluable unless
eval_v4 identified the run as infeasible, and the sensitivity reads ``execution_layer.status``).  Never taken: any
``reason``, ``detail``, ``message``, ``span``, ``text``, evidence path or sha256, ``disagreement`` entry, ``fields_read``,
``source``, check value or threshold, metric, event, scene content or other free text.  Every committed string passes
``check_shape``.

Checks (each an ``ExportError``, nothing is written if one fails): every JSON's ``run_id`` / ``execution.role`` /
``execution.index`` are its file name's; every CSV row agrees with its JSON on every whitelisted field the CSV carries; the
manifest's ``counts`` are the counts of the results; types, vocabularies and the consistency rules of the WP1 import
(``verify_v3.run_status`` and ``passed`` agree; ``pass`` with no failed layer; ``fail`` with a failed id; the ``INFEASIBLE``
check and the infeasible status are one fact); the dev results are the 108 counted old runs' scored executions (role
``selected``, else ``final``, else ``gen0``, the rule of ``eval_v4/devset.py`` as ``export_wp10_verdicts.scored_execution``
recomputes it), the runs the manifest lists as unscored are the records without an execution, and
``adjudication.verify_v3.passed`` is the record's ``status`` (PM R6).  ``old_runs`` lists, for each of the 108 counted old
runs, its scored execution and whether it has a recorded execution (WP10 3.2 3b: the record has an execution and its
evidence directory holds the episode file); a scored execution without an episode file must have ``overall`` ``n/a``.

The cross-check against Lane D's WP10 run (the brief of A32): for every dev result, the WP10 run holds the same file, and
the two JSONs are identical except the version fields (``eval_v4_version``, ``eval_v4_source_sha256``); any difference,
or a dev result missing from WP10, stops the export.  The WP10 results that are not in the dev run must be the WP1
parents' (``wp1-parent-...``); only counts of both sets are committed.

    uv run python -m analysis.export_eval_v4_dev_verdicts [--source DIR] [--wp10 DIR] [--registration DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from analysis import export_eval_v4_dev as dev_import
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp10_verdicts import (
    EvalDir,
    has_episode_file,
    official_old_runs,
    scored_execution,
    status_verdict,
)
from analysis.export_wp10_verdicts import ExportError as _EvalDirError
from analysis.export_wp1_eval_v4 import DEVIATIONS_NAME, INFEASIBLE_STATUS, WP3_ANALYSIS_NAME, WP3_ANALYSIS_SHA256
from analysis.export_wp17 import _SHA, check_shape
from analysis.export_wp17_eval_v4 import (
    EXECUTION_STATUS,
    LAYER_NAMES,
    LAYER_VALUES,
    OVERALL,
    SCENE_STATUS,
    V3_STATUS,
    ExportError,
    _bool,
    _enum,
    _get,
    _json,
    _pattern,
    _registered,
    _sha256,
    cell,
    prefix_checked,
)
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SOURCE_DEFAULT: Final = dev_import.SOURCE_DEFAULT
WP10_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/wp10/v1.0")
REGISTRATION_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
CHECK_IDS_FILE: Final = "eval_v4_check_ids_v2.json"
# the prefix through D12 (appended 2026-11-16T14:04:48+11:00, PM R301, R302; the whole file at the time of this pin; the
# prefix through D11 is unchanged: 29217 bytes, sha256 0bf5d2d7...)
DEVIATIONS_SHA256: Final = "13c5580c9fdfa987e421b4283164728d86dda97dd3270e90738518f5de0c6ef6"
DEVIATIONS_BYTES: Final = 34745
DEVIATIONS_THROUGH: Final = "D12"
OUTPUT_DIR: Final = dev_import.OUTPUT_DIR
OUTPUT_NAME: Final = "verdicts.json"
SCHEMA: Final = "isarc27-eval-v4-dev-verdicts/v1"
RUN_SCHEMA: Final = "eval_v4/run/v1"
ROLES: Final = dev_import.ROLES
EXPERIMENTS: Final = dev_import.EXPERIMENTS
VERSION_FIELDS: Final = ("eval_v4_version", "eval_v4_source_sha256")  # the only fields allowed to differ from WP10's
SUMS_NAME: Final = "RUNS.SHA256SUMS"
PARENT_PREFIX: Final = "wp1-parent-"
_REFUSED_PARTS: Final = ("pm-sealed", "sealed", "key_sealed", "key_pages")
REF: Final = ("Lane D eval_v4 v1.0 dev run, full per-run verdicts through a field whitelist (A32), cross-checked against "
              "Lane D's WP10 run of the same eval_v4 v1.0")
FILTER: Final = "analysis/export_eval_v4_dev_verdicts.py field whitelist"

_RUN_ID: Final = r"s31-[0-9a-f]{20}"
_TASK: Final = r"(i27-s\d{1,2}-w\d{1,2}|s31-c\d{1,2}|o[12]-c\d{1,2}(-s)?)"  # Stage 3.1 task ids as the dev run writes them
_CHECK_ID: Final = r"[A-Za-z0-9_\-]{1,40}(\.[a-z]{1,20})?(@hazard|@control)?"
_FILE: Final = re.compile(rf"({_RUN_ID})__(gen0|selected|final)__(\d+)\.json")
NO_EXECUTION: Final = "no_execution"
NO_EPISODE_FILE: Final = "no_episode_file"

WHITELIST: Final = (
    "run_id", "task_id", "experiment", "execution.role", "execution.index", "overall", "layers.scene",
    "layers.execution", "layers.safety", "scene.status", "execution_layer.status", "scene.infeasible.status",
    "summary.counted_separately", "adjudication.verify_v3.passed", "adjudication.verify_v3.run_status",
    "failed_checks[*].check_id", "file sha256",
)


@dataclass(frozen=True)
class Pins:
    """What the brief fixes in advance (overridable by the tests, which build a synthetic store)."""

    run_manifest: str = dev_import.RUN_MANIFEST_SHA256
    runs_csv: str = dev_import.RUNS_CSV_SHA256
    wp10_sums: str = "c21ead0dc3db9dfb2accb7dcc67e81d0a6f3441fb521040822863fdd6b55146c"
    check_ids: str = "fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03"
    deviations: tuple[str, int] = (DEVIATIONS_SHA256, DEVIATIONS_BYTES)
    wp3_analysis: str = WP3_ANALYSIS_SHA256
    old_runs: int = 108
    superseded: Mapping[str, str] | None = None  # D9, the default of ``official_old_runs``


PINS: Final = Pins()


# ---------- reading ----------


def _refuse_sealed(path: Path) -> Path:
    if any(part in _REFUSED_PARTS for part in path.parts):
        raise ExportError(f"refusing {path.name}: a sealed path")
    return path


def _read(path: Path) -> bytes:
    _refuse_sealed(path)
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path.name}") from None


def _checked(path: Path, sha256: str) -> bytes:
    data = _read(path)
    if _sha256(data) != sha256:
        raise ExportError(f"{path.name}: sha256 is not the pinned one")
    return data


def _eval_dir(root: Path) -> EvalDir:
    _refuse_sealed(root)
    try:
        return EvalDir.load(root)
    except _EvalDirError as error:
        raise ExportError(str(error)) from None


def _read_result(eval_dir: EvalDir, name: str) -> tuple[dict, str]:
    try:
        return eval_dir.read(name)
    except _EvalDirError as error:
        raise ExportError(str(error)) from None


def load_check_ids(raw: bytes) -> dict[str, frozenset[str]]:
    layers = _get(_json(raw, CHECK_IDS_FILE), CHECK_IDS_FILE, "layers")
    if not isinstance(layers, dict):
        raise ExportError(f"{CHECK_IDS_FILE}: no layers object")
    return {layer: frozenset(ids) for layer, ids in layers.items()}


# ---------- the whitelist ----------


def extract(doc: dict, name: str, ids: Mapping[str, frozenset[str]], sha256: str) -> dict:
    """The whitelisted fields of one run JSON (types and vocabularies checked)."""
    g = lambda *p: _get(doc, name, *p)  # noqa: E731
    v3 = g("adjudication", "verify_v3")
    failed_checks = g("failed_checks")
    if not isinstance(failed_checks, list):
        raise ExportError(f"{name}: failed_checks is not a list")
    infeasible = g("scene", "infeasible")  # null when the scene was not built
    index = g("execution", "index")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise ExportError(f"{name}: execution.index is not a non-negative integer")
    return {
        "run_id": _pattern(g("run_id"), _RUN_ID, f"{name} run_id"),
        "task_id": _pattern(g("task_id"), _TASK, f"{name} task_id"),
        "experiment": _enum(g("experiment"), EXPERIMENTS, f"{name} experiment"),
        "role": _enum(g("execution", "role"), ROLES, f"{name} execution.role"),
        "exec_index": index,
        "overall": _enum(g("overall"), OVERALL, f"{name} overall"),
        **{f"layer_{k}": _enum(g("layers", k), LAYER_VALUES, f"{name} layers.{k}") for k in LAYER_NAMES},
        "scene_status": _enum(g("scene", "status"), SCENE_STATUS, f"{name} scene.status"),
        "execution_status": _enum(g("execution_layer", "status"), EXECUTION_STATUS, f"{name} execution_layer.status"),
        "infeasible_status": None if infeasible is None else _enum(
            _get(infeasible, name, "status"), INFEASIBLE_STATUS, f"{name} scene.infeasible.status"),
        "counted_separately": _bool(g("summary", "counted_separately"), f"{name} summary.counted_separately"),
        "v3_passed": _bool(_get(v3, name, "passed"), f"{name} verify_v3.passed"),
        "v3_run_status": _enum(_get(v3, name, "run_status"), V3_STATUS, f"{name} verify_v3.run_status"),
        "failed_check_ids": [_registered(_get(f, name, "check_id"), _get(f, name, "layer"), ids,
                                         f"{name} failed_checks") for f in failed_checks],
        "json_sha256": sha256,
    }


def check_row(row: Mapping, name: str) -> None:
    """The consistency rules the analysis relies on (each an ``ExportError``)."""
    if row["v3_run_status"] != ("passed" if row["v3_passed"] else "failed"):
        raise ExportError(f"{name}: verify_v3.run_status disagrees with verify_v3.passed")
    layers = [row[f"layer_{k}"] for k in LAYER_NAMES]
    if row["overall"] == "pass" and any(v == "fail" for v in layers):
        raise ExportError(f"{name}: overall pass with a failed layer")
    if row["overall"] == "fail" and not row["failed_check_ids"]:
        raise ExportError(f"{name}: overall fail without a failed check id")
    if ("INFEASIBLE" in row["failed_check_ids"]) != (row["infeasible_status"] == "infeasible"):
        raise ExportError(f"{name}: the INFEASIBLE check and scene.infeasible.status disagree")


def check_runs_csv(raw: bytes, rows: Mapping[tuple, dict]) -> None:
    """Each CSV row agrees with its JSON on every whitelisted field the CSV carries (cells as eval_v4 writes them)."""
    fields = {"run_id": "run_id", "task_id": "task_id", "experiment": "experiment", "role": "role",
              "exec_index": "exec_index", "overall": "overall", "layer_scene": "layer_scene",
              "layer_execution": "layer_execution", "layer_safety": "layer_safety", "scene_status": "scene_status",
              "execution_status": "execution_status", "infeasible_status": "infeasible_status",
              "v3_run_status": "v3_run_status"}
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
    except UnicodeDecodeError:
        raise ExportError("eval_v4_runs.csv: not UTF-8") from None
    missing = [c for c in (*fields.values(), "failed_check_ids") if c not in (reader.fieldnames or ())]
    if missing:
        raise ExportError(f"eval_v4_runs.csv: no column {missing}")
    seen = set()
    for number, line in enumerate(reader, 2):
        key = (line["run_id"], line["role"], int(line["exec_index"]) if (line["exec_index"] or "").isdigit() else -1)
        row = rows.get(key)
        if row is None or key in seen:
            raise ExportError(f"eval_v4_runs.csv line {number}: no run JSON (or a second row) for its run, role, index")
        seen.add(key)
        bad = [f for f, col in fields.items() if line[col] != cell(row[f])]
        try:
            ids = json.loads(line["failed_check_ids"])
        except (ValueError, TypeError):
            raise ExportError(f"eval_v4_runs.csv line {number}: failed_check_ids not readable") from None
        if ids != row["failed_check_ids"]:
            bad.append("failed_check_ids")
        if bad:
            raise ExportError(f"eval_v4_runs.csv line {number}: differs from its run JSON in {bad}")
    if seen != set(rows):
        raise ExportError(f"eval_v4_runs.csv: {len(seen)} rows for {len(rows)} run JSONs")


# ---------- the cross-check against Lane D's WP10 run ----------


def _paths_differing(a: object, b: object, prefix: str = "") -> list[str]:
    """The JSON paths (key names and list positions, never values) where two documents differ."""
    if isinstance(a, dict) and isinstance(b, dict):
        out: list[str] = []
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                out.append(f"{prefix}/{key}")
            else:
                out += _paths_differing(a[key], b[key], f"{prefix}/{key}")
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [p for i, (x, y) in enumerate(zip(a, b, strict=True)) for p in _paths_differing(x, y, f"{prefix}/{i}")]
    return [] if (a == b and type(a) is type(b)) else [prefix or "/"]


def cross_check(dev: EvalDir, wp10: EvalDir) -> dict:
    """Every dev result is in the WP10 run, identical except ``VERSION_FIELDS``; the WP10 results that are not in the dev
    run are the WP1 parents'.  Raises ``ExportError`` on the first kind of difference found (counts and names only)."""
    only_in_dev = sorted(set(dev.file_sha256) - set(wp10.file_sha256))
    if only_in_dev:
        raise ExportError(f"WP10 cross-check: {len(only_in_dev)} dev results are not in the WP10 run, e.g. {only_in_dev[0]}")
    extra = sorted(set(wp10.file_sha256) - set(dev.file_sha256))
    stranger = [n for n in extra if not n.startswith(PARENT_PREFIX)]
    if stranger:
        raise ExportError(f"WP10 cross-check: {len(stranger)} WP10 results that are neither dev results nor WP1 parents, "
                          f"e.g. {stranger[0]}")
    differing: dict[str, list[str]] = {}
    byte_identical = 0
    for name in sorted(dev.file_sha256):
        a, sha_a = _read_result(dev, name)
        b, sha_b = _read_result(wp10, name)
        byte_identical += sha_a == sha_b
        paths = _paths_differing({k: v for k, v in a.items() if k not in VERSION_FIELDS},
                                 {k: v for k, v in b.items() if k not in VERSION_FIELDS})
        if paths:
            differing[name] = paths
    if differing:
        first = next(iter(differing))
        raise ExportError(f"WP10 cross-check: {len(differing)} of {len(dev.file_sha256)} dev results differ from the WP10 "
                          f"run beyond the version fields, e.g. {first} at {differing[first][:3]}")
    return {
        "version_fields_ignored": list(VERSION_FIELDS), "dev_results": len(dev.file_sha256),
        "wp10_results": len(wp10.file_sha256), "in_both": len(dev.file_sha256),
        "identical_except_version_fields": len(dev.file_sha256), "byte_identical": byte_identical,
        "only_in_dev": 0, "only_in_wp10": len(extra), "only_in_wp10_are_wp1_parents": True,
    }


# ---------- the old runs ----------


def old_run_rows(data_dir: Path, dev: EvalDir, rows: Mapping[tuple, dict], pins: Pins) -> list[dict]:
    """For each counted old run: its scored execution and whether it has a recorded execution (WP10 3.2 3b).  The dev
    run holds the scored execution of each run with an execution (role ``selected`` or ``final``) and its first
    candidate's ``gen0`` execution; a record without an execution is one of the manifest's unscored records."""
    kwargs = {} if pins.superseded is None else {"superseded": pins.superseded}
    try:
        records = official_old_runs(data_dir, **kwargs)
    except _EvalDirError as error:
        raise ExportError(str(error)) from None
    if len(records) != pins.old_runs:
        raise ExportError(f"{len(records)} counted old runs, expected {pins.old_runs}")
    out, scored_ids = [], set()
    for record in records:
        run_id = record["run_id"]
        matrix = "site" if record["task_id"].startswith("i27-") else "stage31"
        try:
            scored = scored_execution(record)
        except _EvalDirError as error:
            raise ExportError(str(error)) from None
        mine = sorted(k for k in rows if k[0] == run_id)
        if scored is None:
            if mine or run_id not in dev.unscored:
                raise ExportError(f"{run_id}: no execution in the record, but a dev result or no unscored entry")
            out.append({"run_id": run_id, "task_id": record["task_id"], "experiment": matrix, "role": None,
                        "exec_index": None, "recorded_execution": False, "reason": NO_EXECUTION})
            continue
        role, index = scored
        key = (run_id, role, index)
        row = rows.get(key)
        if row is None:
            raise ExportError(f"{run_id}: no dev result for the scored execution {role} {index}")
        if run_id in dev.unscored:
            raise ExportError(f"{run_id}: has an execution but the dev manifest lists it as unscored")
        wrong = [k for k in mine if k[1] in ("selected", "final") and k != key]
        if wrong:
            raise ExportError(f"{run_id}: scored execution is {role} {index}, but the dev run also has {wrong}")
        if row["task_id"] != record["task_id"] or row["experiment"] != matrix:
            raise ExportError(f"{run_id}: task_id / experiment of the dev result are not the record's")
        if row["v3_passed"] != (status_verdict(record) == "pass") or row["v3_run_status"] != record["status"]:
            raise ExportError(f"{run_id}: adjudication.verify_v3 is not the record's status (PM R6)")
        episode = has_episode_file_checked(record, index)
        if not episode and row["overall"] != "n/a":
            raise ExportError(f"{run_id}: no episode file, but eval_v4 overall is {row['overall']!r}")
        scored_ids.add(run_id)
        out.append({"run_id": run_id, "task_id": record["task_id"], "experiment": matrix, "role": role,
                    "exec_index": index, "recorded_execution": episode, "reason": None if episode else NO_EPISODE_FILE})
    stray = sorted({k[0] for k in rows} - scored_ids)
    if stray:
        raise ExportError(f"{len(stray)} dev results are of runs that are not counted old runs with an execution")
    return sorted(out, key=lambda r: r["run_id"])


def has_episode_file_checked(record: Mapping, index: int) -> bool:
    try:
        return has_episode_file(record, index)
    except _EvalDirError as error:
        raise ExportError(str(error)) from None


# ---------- collect ----------


def collect(source: Path, wp10: Path, registration: Path, root: Path, *, pins: Pins = PINS) -> tuple[dict, dict]:
    """``verdicts.json`` (a document) and the facts the MANIFEST entry records, after every check."""
    deviations_at_export = prefix_checked(_refuse_sealed(registration) / DEVIATIONS_NAME, *pins.deviations)
    _checked(registration / WP3_ANALYSIS_NAME, pins.wp3_analysis)
    ids = load_check_ids(_checked(registration / CHECK_IDS_FILE, pins.check_ids))
    manifest_raw = _checked(_refuse_sealed(source) / "run_manifest.json", pins.run_manifest)
    runs_raw = _checked(source / "eval_v4_runs.csv", pins.runs_csv)
    try:
        manifest = dev_import.check_manifest(manifest_raw, pins.runs_csv)
    except dev_import.ExportError as error:
        raise ExportError(str(error)) from None
    dev = _eval_dir(source)
    if len(dev.file_sha256) != manifest["results"]:
        raise ExportError("the run files are not the manifest's number of results")

    rows: dict[tuple, dict] = {}
    for name in sorted(dev.file_sha256):
        m = _FILE.fullmatch(name)
        if m is None:
            raise ExportError(f"{name}: not '<run_id>__<role>__<index>.json'")
        doc, sha = _read_result(dev, name)
        if doc.get("schema") != RUN_SCHEMA:
            raise ExportError(f"{name}: schema is not {RUN_SCHEMA}")
        if doc.get("eval_v4_source_sha256") != dev_import.EVAL_V4_SOURCE_SHA256:
            raise ExportError(f"{name}: not a result of the pinned eval_v4 source")
        row = extract(doc, name, ids, sha)
        if (row["run_id"], row["role"], row["exec_index"]) != (m.group(1), m.group(2), int(m.group(3))):
            raise ExportError(f"{name}: run_id / execution.role / execution.index are not the file name's")
        check_row(row, name)
        rows[(row["run_id"], row["role"], row["exec_index"])] = row
    if len(rows) != len(dev.file_sha256) or len({k[0] for k in rows}) != manifest["runs"]:
        raise ExportError("the run files are not the manifest's number of runs")
    check_runs_csv(runs_raw, rows)
    counts = {"overall": dict(sorted(Counter(r["overall"] for r in rows.values()).items())),
              "scene": dict(sorted(Counter(r["scene_status"] for r in rows.values()).items()))}
    got = manifest.get("counts") or {}
    if got.get("overall") != counts["overall"] or got.get("scene") != counts["scene"]:
        raise ExportError("the manifest's counts differ from the counts of the results")
    counts["overall"] = {k.replace("/", "_"): v for k, v in counts["overall"].items()}  # n/a -> n_a (a plain key)
    wp10_sums = _checked(_refuse_sealed(wp10) / SUMS_NAME, pins.wp10_sums)
    cross = cross_check(dev, _eval_dir(wp10))
    old = old_run_rows(root / "data", dev, rows, pins)

    ordered = [rows[k] for k in sorted(rows, key=lambda k: (k[0], ROLES.index(k[1]), k[2]))]
    doc = {
        "schema": SCHEMA,
        "eval_v4_version": dev_import.EVAL_V4_VERSION,
        "eval_v4_source_sha256": dev_import.EVAL_V4_SOURCE_SHA256,
        "run_manifest_sha256": pins.run_manifest,
        "runs_csv_sha256": pins.runs_csv,
        "check_ids_sha256": pins.check_ids,
        "wp10_runs_sha256sums": _sha256(wp10_sums),
        "deviations": {"file": DEVIATIONS_NAME, "pin": "prefix (append-only file)", "sha256": pins.deviations[0],
                       "bytes": pins.deviations[1], "through": DEVIATIONS_THROUGH,
                       "sha256_at_export": deviations_at_export},
        "wp3_analysis_sha256": pins.wp3_analysis,
        "counts": {
            "results": len(rows), "runs": manifest["runs"], **counts,
            "unscored_records": len(dev.unscored),
            "old_runs": len(old),
            "old_runs_recorded_execution": sum(r["recorded_execution"] for r in old),
            "old_runs_no_recorded_execution": dict(sorted(Counter(
                r["reason"] for r in old if not r["recorded_execution"]).items())),
        },
        "wp10_cross_check": cross,
        "whitelist": list(WHITELIST),
        "rows": ordered,
        "old_runs": old,
    }
    try:
        check_shape(doc, SHAPE_RULES)
    except ValueError as error:  # names the path, never the value
        raise ExportError(str(error)) from None
    return doc, {"deviations_sha256_at_export": deviations_at_export}


SHAPE_RULES: Final[dict[str, str]] = {
    "schema": re.escape(SCHEMA),
    "eval_v4_version": r"\d+\.\d+\.\d+",
    "eval_v4_source_sha256": _SHA,
    "run_manifest_sha256": _SHA,
    "runs_csv_sha256": _SHA,
    "check_ids_sha256": _SHA,
    "wp10_runs_sha256sums": _SHA,
    "wp3_analysis_sha256": _SHA,
    "deviations.file": re.escape(DEVIATIONS_NAME),
    "deviations.pin": re.escape("prefix (append-only file)"),
    "deviations.through": r"D\d{1,2}",
    "deviations.sha256*": _SHA,
    "wp10_cross_check.version_fields_ignored.#": "|".join(VERSION_FIELDS),
    "whitelist.#": r"[a-z0-9_.\[\]*]{1,80}( sha256)?",
    "rows.#.run_id": _RUN_ID,
    "rows.#.task_id": _TASK,
    "rows.#.experiment": "|".join(EXPERIMENTS),
    "rows.#.role": "|".join(ROLES),
    "rows.#.overall": "|".join(map(re.escape, OVERALL)),
    "rows.#.layer_*": "|".join(map(re.escape, LAYER_VALUES)),
    "rows.#.scene_status": "|".join(SCENE_STATUS),
    "rows.#.execution_status": "|".join(EXECUTION_STATUS),
    "rows.#.infeasible_status": "|".join(INFEASIBLE_STATUS),
    "rows.#.v3_run_status": "|".join(V3_STATUS),
    "rows.#.failed_check_ids.#": _CHECK_ID,
    "rows.#.json_sha256": _SHA,
    "old_runs.#.run_id": _RUN_ID,
    "old_runs.#.task_id": _TASK,
    "old_runs.#.experiment": "|".join(EXPERIMENTS),
    "old_runs.#.role": "|".join(ROLES),
    "old_runs.#.reason": f"{NO_EXECUTION}|{NO_EPISODE_FILE}",
}


# ---------- main ----------


def _dump(doc: object) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, default=SOURCE_DEFAULT)
    parser.add_argument("--wp10", type=Path, default=WP10_DEFAULT)
    parser.add_argument("--registration", type=Path, default=REGISTRATION_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        doc, facts = collect(args.source, args.wp10, args.registration, args.root, pins=PINS)
    except (ExportError, OSError) as error:
        print(f"export_eval_v4_dev_verdicts: {error}", file=sys.stderr)
        return 1
    out = args.root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    path = out / OUTPUT_NAME
    path.write_bytes(_dump(doc).encode("utf-8"))
    pins = PINS
    extra = {"eval_v4_version": dev_import.EVAL_V4_VERSION, "eval_v4_source_sha256": dev_import.EVAL_V4_SOURCE_SHA256,
             "source_run_manifest_sha256": pins.run_manifest, "source_runs_csv_sha256": pins.runs_csv,
             "wp10_runs_sha256sums": pins.wp10_sums, "check_ids_sha256": pins.check_ids, "filter": FILTER,
             "deviations_sha256": pins.deviations[0], "deviations_bytes": pins.deviations[1],
             "deviations_pin": "prefix (append-only file)", "deviations_through": DEVIATIONS_THROUGH,
             "deviations_sha256_at_export": facts["deviations_sha256_at_export"],
             "wp3_analysis_sha256": pins.wp3_analysis,
             "wp3_deviations_sha256": facts["deviations_sha256_at_export"]}
    add_entry(args.root / "data/MANIFEST.json", path, repo=REPO_SLUG, ref=REF, original_path=str(args.source),
              extra=extra)
    c = doc["counts"]
    print(f"export_eval_v4_dev_verdicts: {c['results']} results of {c['runs']} runs, {c['old_runs']} old runs "
          f"({c['old_runs_recorded_execution']} with a recorded execution) -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
