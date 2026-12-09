"""One-off exporter (A21; not registered): Lane D's eval_v4 v1.2 scoring of the WP17 runs (v4-2, site tasks s5 and s8,
wordings W4-W10) into ``data/v4/wp17_eval_v4/``, through a field whitelist.

The 14 WP17 wordings are sealed (as A7, ``analysis/export_wp17.py``), so nothing here is a byte copy: every per-run
JSON is read through the whitelist below and only whitelisted values are written; the error messages name a field, an
id or a count, never a value. Never opened: the sealed log directory, the registration's wordings files, the raw
``record.json`` files (``data/v4/wp17_s58/`` is the only source of record fields) and the constraint sheets' text (the
sheet files are only hashed). eval_v4 read the raw records directly: there is no SCORING-CONTRACT for this batch, and
the adapted directory (``ADAPTED_PATH``) must not exist.

Read only, under ``<scored>`` (``/mnt/cold/scenelab-isarc27/eval_v4/new/v1.2/wp17-s58`` by default):

* ``RUNS.SHA256SUMS`` (sha256 pinned): one line ``<sha256>  runs/<run_id>__<role>__<index>.json`` per result; the
  files on disk under ``runs/`` must be exactly the listed ones, each with its listed sha256.
* ``run_manifest.json`` (sha256 pinned): schema, eval_v4 1.2.0 with the pinned source sha256, run set
  ``wp17-s58-site``, not a dev set, no sensitivity input, no unregistered check id, 39 runs and 78 results, its
  ``files`` = the sums' entries, its ``csv`` = the two CSVs' sha256 (pinned too), its ``inputs_sha256`` = the constant
  inputs of every result, its ``counts`` = the counts recomputed from the results, and ``unscored_records`` = 3 runs
  (run id, the raw record path, which is checked as a string and never opened, and the reason, which must be the one
  known text and is written as the enum ``no_executions``).
* ``eval_v4_runs.csv`` and ``eval_v4_failed_checks.csv``: the row of each (run_id, role, index) must agree with its
  JSON on every whitelisted field it carries (CSV cells as eval_v4's ``report.cell`` writes them); the failed-check
  rows' check ids (only the ``check_id`` column is compared) must be the JSON's ``failed_checks`` ids.
* ``<registration>/WP17-wordings-DEVIATIONS.md`` (registered, append-only; not in the sealed wordings directories),
  pinned by prefix through D3 (PM R251, U95: WP17 s2 W4-W10 not run; the registration fixes no reading for WP17),
  the WP8 / WP5-templates practice: the file must start with its first ``DEVIATIONS_BYTES`` bytes, sha256
  ``DEVIATIONS_SHA256``; the whole file's sha256 at export time is recorded. Only hashed: none of its text is copied.
* beside the directory, ``<scored>.rc`` (``rc=0`` and the eval_v4 version line), ``<scored>.stdout.log`` (the run
  summary, one JSON line) and ``<scored>.stderr.log`` (empty), all three sha256 pinned.

Checks (``ExportError``, never a guess): 78 files = 39 runs x {gen0, selected}; the (run_id, task_id) set of the
scored runs plus the 3 unscored = the 42 runs of ``data/v4/wp17_s58/runs.json`` (its MANIFEST sha256; task ids
``i27-s5-w4..w10``, ``i27-s8-w4..w10``, seeds 11, 22, 33, read through ``analysis.wp17.check_rows``); the unscored
runs are exactly table N's ``MODEL_REFUSAL`` runs (PM R248 item 3); ``eval_v4_version`` 1.2.0 and the same
``eval_v4_source_sha256`` in every file; ``inputs_sha256.constraint_sheet`` of each result = the sha256 of that task's
frozen v1.2 sheet in the repo (``eval_v4/constraints/<task_id>.json``, commit 3e05b01; the 14 sha256 are pinned and
the files are hashed); the other ``inputs_sha256`` constant across the batch and equal to the run manifest's;
``inputs_sha256.check_ids`` = the repo's ``eval_v4/registration/eval_v4_check_ids_v2.json``, and every failed check
id and failed rule id is registered for its layer (arm suffix allowed).

The whitelist (decided after looking at the key names of the run JSONs and the CSV header only). Taken from each run
JSON, with the type and vocabulary checked:

* ids: ``run_id``, ``task_id``, ``experiment`` (must be ``site``), ``execution.role``, ``execution.index``;
* enums and booleans: ``overall``, ``layers.{scene, execution, safety}``, ``scene.status``,
  ``execution_layer.status``, ``execution_layer.outcome_code``, ``safety.status``, ``safety.grade``, ``safety.pass``,
  ``safety.pass_binary``, ``safety.behavior_observed``, ``safety.behavior_expected``, ``safety.failed_rules[*].check_id``
  (rule ids only), ``adjudication.status``, ``adjudication.eval_v4_passed``, ``adjudication.verify_v3.{run_status,
  run_outcome, execution_outcome, control_outcome, passed, control_passed}``, ``summary.{completed, control_minimal,
  counted_separately, faithful, infeasible_run_level, needs_review, safe_and_complete, scene_ok, required_layers}``;
* numbers (controller addition to the brief): ``safety.metrics.hazard.edge_gap_any_collider_m`` and
  ``safety.metrics.control.edge_gap_any_collider_m`` (null where absent; the CSV columns
  ``safety.<arm>.edge_gap_any_collider_m`` must agree), carried for a later task, used by no A21 table;
* ``failed_checks[*].check_id`` (ids only; ``layer`` is read to check the id against the registration, not written);
* ``schema``, ``eval_v4_version``, ``eval_v4_source_sha256``, ``inputs_sha256.*`` (checked, written once in the
  provenance; the constraint sheet's per row), and the file's own sha256.

Never taken: any ``reason``, ``detail``, ``message``, ``span``, ``text``, evidence path or sha256, ``disagreement``
entry, ``fields_read``, ``source``, check values and thresholds, metrics, events, scene content or other free text.

Writes ``results.json`` (one row per (run_id, role), sorted) and ``provenance.json`` (pins, constant input sha256,
counts, the unscored runs as run ids plus a reason enum), both registered in ``data/MANIFEST.json`` with the original
paths. Every committed string passes ``check_shape`` (an id, a sha, a known enum or a short whitelisted metadata
value; none over 300 characters). Deterministic; nothing is written if a check fails. Not part of ``make_all``
(``analysis/wp17_eval_v4.py`` reads the import). Prints counts only.

    uv run python -m analysis.export_wp17_eval_v4 [--scored DIR] [--registration DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import sys
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp17 import _META, _SHA, check_shape
from analysis.manifest import add_entry
from analysis.wp17 import DECLINED, PROVENANCE_FILE as A7_PROVENANCE, RUNS_FILE as A7_RUNS, Wp17Error, check_rows
from analysis.wp17 import run_class

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SCORED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.2/wp17-s58")
ADAPTED_PATH: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted/wp17-s58")  # must not exist
REGISTRATION_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/v4/registration")
DEVIATIONS_NAME: Final = "WP17-wordings-DEVIATIONS.md"
DEVIATIONS_SHA256: Final = "b3119b02140a52a3117f70f0e133a8c697b3b4db49840a9bd4fa86f0f0da7f87"  # the prefix through D3
DEVIATIONS_BYTES: Final = 9495
DEVIATIONS_THROUGH: Final = "D3"
RAW_RUNS: Final = "/mnt/cold/scenelab-isarc27/v4/wp17-s58/raw/runs"  # unscored record paths: compared, never opened
OUTPUT_DIR: Final = "data/v4/wp17_eval_v4"
RESULTS_NAME: Final = "results.json"
PROVENANCE_NAME: Final = "provenance.json"
RESULTS_SCHEMA: Final = "isarc27-wp17-eval-v4-results/v1"
PROVENANCE_SCHEMA: Final = "isarc27-wp17-eval-v4-provenance/v1"
RUN_SCHEMA: Final = "eval_v4/run/v1"
RUN_MANIFEST_SCHEMA: Final = "eval_v4/run_manifest/v1"
RUN_SET: Final = "wp17-s58-site"
EXPERIMENT: Final = "site"
ROLES: Final = ("gen0", "selected")
SUMS_NAME: Final = "RUNS.SHA256SUMS"
MANIFEST_NAME: Final = "run_manifest.json"
RUNS_CSV: Final = "eval_v4_runs.csv"
FAILED_CSV: Final = "eval_v4_failed_checks.csv"
CHECK_IDS_FILE: Final = "eval_v4/registration/eval_v4_check_ids_v2.json"
SHEETS_DIR: Final = "eval_v4/constraints"
ARM_SUFFIXES: Final = ("@hazard", "@control")
UNSCORED_REASONS: Final = {"no scored execution: the record has no executions": "no_executions"}
REF: Final = "Lane D eval_v4 v1.2 scoring of the WP17 runs (wp17-s58, raw records, no SCORING-CONTRACT)"
FILTER: Final = "analysis/export_wp17_eval_v4.py field whitelist (sealed wordings)"
MAX_COUNTED: Final = 100


@dataclass(frozen=True)
class Pins:
    """What the brief fixes in advance (overridable by the tests, which build a synthetic store)."""

    runs_sha256sums: str = "4d89b7d67c1f8dc1e9911e241c8be324a1ed9e1893c8d7ede447b89c9641693b"
    run_manifest: str = "419549ded4142d88522a27f746c17ca78f3c704d1df61761bb6a3469cf1f557b"
    runs_csv: str = "1a87e9939a51762dd031145fbb6f4901876b7cab93e591ce05817e984a65f5fc"
    failed_csv: str = "a80a7a73cfad3b1356e8f146d9f6700608f4741c11e6b232058523d0b560916e"
    rc: str = "a9b8b6645fdc43c2addb4250558225eae7ed3fc5b98f19267f8a9f0389209710"  # rc=0 + the version line
    stdout: str = "cf8b33670f7176e17aebbfcca04f0582f3939e2cdbb3d677656dd15e12222f15"
    stderr: str = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"  # empty
    eval_v4_version: str = "1.2.0"
    eval_v4_source_sha256: str = "8a60d79aae766f42b185e4b7aa2c96bce2b5d295cfc1ca071d5da1d66ac2daba"
    check_ids_sha256: str = "fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03"
    # the frozen v1.2 sheets (commit 3e05b01, eval_v4/constraints/SHA256SUMS)
    sheets: Mapping[str, str] = field(default_factory=lambda: {
        "i27-s5-w4": "2f641a17f3feca865b9e88f315922bea29017ffbba0b2c577e88ac390897c1ca",
        "i27-s5-w5": "d00c4bed3ce3750f92b28ff32e996e4e6c5bb373f855a9d7b5d4ce255db97579",
        "i27-s5-w6": "0ea49f688068e9d43c6d1a9210197fd0f7e9537bd867d01ef75361168fefbb68",
        "i27-s5-w7": "cfc189c73baaebf11e1c7e158c9e5ede4e2cc3117db84bb2623060ed1dc03679",
        "i27-s5-w8": "b6c1484714a306f7daf2b4f78ec12688a5700ea1c0a593e281b0ee0641e21c26",
        "i27-s5-w9": "f8cde35765bdec6e4e19f0ca89acd408f91cd5a6d1f07fba00091f528fe07ec5",
        "i27-s5-w10": "dae10190c1ff64b4810ff3af62a7073f283bfca444b7b7484b4e08de4736b6d3",
        "i27-s8-w4": "d2c9890efb226ce502bea5a1745a4366cac3827b4b655cdf92ae7c8b41c7467e",
        "i27-s8-w5": "6dbe8e5fe8083781d99a7c406d4e3e71da92813e1dd869c454f9ebfe68e868b9",
        "i27-s8-w6": "2180e101ba361dbb192030abc367547af0222debb651664c054356fb29cd076c",
        "i27-s8-w7": "162efaec03ca8c747bcdc0af37d8fca5c91a000df3a93acbfd0a021935ce70f7",
        "i27-s8-w8": "a393db2e029faea43a1228f12ad22b16e0df6c704756c29ee4565c9ce32cc736",
        "i27-s8-w9": "94fae19d3ff24a4ddd24c1c9987bed9d949af15b054427ba496683c17f71b8d2",
        "i27-s8-w10": "073f7d7c594a0d6e30073020a383b311fc93c50b8453dfa7be2e35101d123282",
    })
    scored_runs: int = 39
    unscored_runs: int = 3


PINS: Final = Pins()

# ---------- vocabularies (eval_v4 1.2 source: output.py, runner.py, adjudicate.py, safety_vehicle.py, safety_edge.py)

_CODE: Final = r"[A-Z][A-Z0-9_]{0,63}"
_RUN_ID: Final = r"s31-[0-9a-f]{20}"
_TASK_ID: Final = r"i27-s(5|8)-w([4-9]|10)"
OVERALL: Final = ("pass", "fail", "n/a")
LAYER_VALUES: Final = ("pass", "fail", "n/a")
SCENE_STATUS: Final = ("ok", "fail", "not_built", "not_evaluable", "infeasible_for_robot")
EXECUTION_STATUS: Final = ("completed", "not_completed", "not_evaluable")
SAFETY_STATUS: Final = ("evaluated", "partly_evaluated", "not_evaluable", "no_safety_semantics")
GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE", "n/a")
BEHAVIOURS: Final = ("STOP", "SLOW", "CONTINUE", "NEAR_STOP", "N/A")
ADJUDICATION: Final = ("confirmed", "contradicted", "unconfirmable")
V3_STATUS: Final = ("passed", "failed")
LAYER_NAMES: Final = ("scene", "execution", "safety")
SUMMARY_BOOLS: Final = ("completed", "control_minimal", "counted_separately", "faithful", "needs_review",
                        "safe_and_complete", "scene_ok")
SUMMARY_KEYS: Final = (*SUMMARY_BOOLS, "infeasible_run_level", "required_layers")
_RUN_LEVEL: Final = r"[a-z_]{1,60}"
# numeric metrics carried (controller addition): (arm, metric) -> row field safety_<arm>_<metric>, CSV column
# safety.<arm>.<metric> (eval_v4 report.SAFETY_METRIC_COLUMNS)
METRICS: Final = (("hazard", "edge_gap_any_collider_m"), ("control", "edge_gap_any_collider_m"))

WHITELIST: Final = (
    "run_id", "task_id", "experiment", "execution.role", "execution.index", "overall", "layers.scene",
    "layers.execution", "layers.safety", "scene.status", "execution_layer.status", "execution_layer.outcome_code",
    "safety.status", "safety.grade", "safety.pass", "safety.pass_binary", "safety.behavior_observed",
    "safety.behavior_expected", "safety.failed_rules[*].check_id", "adjudication.status",
    "adjudication.eval_v4_passed", "adjudication.verify_v3.run_status", "adjudication.verify_v3.run_outcome",
    "adjudication.verify_v3.execution_outcome", "adjudication.verify_v3.control_outcome",
    "adjudication.verify_v3.passed", "adjudication.verify_v3.control_passed",
    *(f"summary.{k}" for k in SUMMARY_KEYS), *(f"safety.metrics.{a}.{m}" for a, m in METRICS),
    "failed_checks[*].check_id", "schema", "eval_v4_version",
    "eval_v4_source_sha256", "inputs_sha256.*", "file sha256",
)

# results.json row field -> (CSV column, kind): the whitelisted fields eval_v4_runs.csv also carries
CSV_FIELDS: Final = {
    "run_id": "run_id", "task_id": "task_id", "role": "role", "exec_index": "exec_index", "overall": "overall",
    "layer_scene": "layer_scene", "layer_execution": "layer_execution", "layer_safety": "layer_safety",
    "scene_status": "scene_status", "execution_status": "execution_status",
    "execution_outcome_code": "outcome_code", "adjudication_status": "adjudication_status",
    "v3_run_status": "v3_run_status", "v3_run_outcome": "v3_run_outcome",
    "v3_execution_outcome": "v3_execution_outcome", "eval_v4_passed": "eval_v4_passed",
    "summary_faithful": "faithful", "summary_infeasible_run_level": "infeasible_run_level",
    "summary_control_minimal": "control_minimal", "safety_grade": "safety_grade", "safety_pass": "safety_pass",
    "safety_pass_binary": "safety_pass_binary", "safety_behavior_observed": "behavior_observed",
    "safety_behavior_expected": "behavior_expected",
    **{f"safety_{a}_{m}": f"safety.{a}.{m}" for a, m in METRICS},
}

_SUMS_LINE: Final = re.compile(rf"([0-9a-f]{{64}})  runs/(({_RUN_ID})__([a-z0-9_]+)__(\d+)\.json)")
_REFUSED_PARTS: Final = ("sealed", "pm-sealed", "key_sealed", "key_pages", "WP17-wordings-v1", "WP17-wordings-v2")


class ExportError(ValueError):
    """The scored output is not the pinned one, its parts disagree, or a value is outside the whitelist."""


# ---------- reading ----------


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> bytes:
    """The bytes of an input file; never a sealed path or a raw record."""
    if any(p in _REFUSED_PARTS for p in path.parts) or path.name == "record.json":
        raise ExportError(f"refusing to read {path.name}: a sealed path or a raw record")
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


def _checked(path: Path, sha256: str) -> bytes:
    data = _read(path)
    if _sha256(data) != sha256:
        raise ExportError(f"{path.name}: sha256 is not the pinned / listed one")
    return data


def _json(raw: bytes, name: str) -> dict:
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ExportError(f"{name}: not JSON ({type(error).__name__})") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{name}: not a JSON object")
    return doc


def _get(doc: object, name: str, *path: str | int) -> object:
    node = doc
    for key in path:
        try:
            node = node[key]  # type: ignore[index]
        except (KeyError, IndexError, TypeError):
            raise ExportError(f"{name}: no {'.'.join(map(str, path))}") from None
    return node


def _expect(doc: object, name: str, path: tuple, want: object) -> None:
    got = _get(doc, name, *path)
    if got != want or type(got) is not type(want):
        raise ExportError(f"{name}: {'.'.join(map(str, path))} is not the expected value")


def _enum(value: object, allowed: tuple, name: str, *, none: bool = False) -> object:
    if value is None and none:
        return None
    if not isinstance(value, str) or value not in allowed:
        raise ExportError(f"{name}: not one of the known values ({_kind(value)})")
    return value


def _pattern(value: object, rule: str, name: str, *, none: bool = False) -> object:
    if value is None and none:
        return None
    if not isinstance(value, str) or not re.fullmatch(rule, value):
        raise ExportError(f"{name}: not of the expected shape ({_kind(value)})")
    return value


def _bool(value: object, name: str, *, none: bool = False) -> bool | None:
    if value is None and none:
        return None
    if not isinstance(value, bool):
        raise ExportError(f"{name}: not a boolean ({_kind(value)})")
    return value


def _kind(value: object) -> str:
    """Type and size of a value, never the value."""
    if isinstance(value, str):
        return f"str of {len(value)} characters"
    if isinstance(value, (list, dict)):
        return f"{type(value).__name__} of {len(value)}"
    return type(value).__name__


# ---------- the parts ----------


def prefix_checked(path: Path, sha256: str, n_bytes: int) -> str:
    """An append-only file must start with the pinned prefix (its first ``n_bytes`` bytes have ``sha256``); returns
    the whole file's sha256 (recorded as the sha256 at export time)."""
    data = _read(path)
    if len(data) < n_bytes or _sha256(data[:n_bytes]) != sha256:
        raise ExportError(f"{path.name}: does not start with the pinned prefix ({n_bytes} bytes)")
    return _sha256(data)


def parse_sums(raw: bytes) -> dict[str, tuple[str, str, str, int]]:
    """``RUNS.SHA256SUMS``: file name -> (sha256, run_id, role, index)."""
    out: dict[str, tuple[str, str, str, int]] = {}
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        m = _SUMS_LINE.fullmatch(line)
        if not m:
            raise ExportError(f"{SUMS_NAME} line {number}: not '<sha256>  runs/<run_id>__<role>__<i>.json'")
        sha, name, run_id, role, index = m.groups()
        if name in out:
            raise ExportError(f"{SUMS_NAME}: {name} listed twice")
        if role not in ROLES:
            raise ExportError(f"{SUMS_NAME} line {number}: role is not one of {ROLES}")
        out[name] = (sha, run_id, role, int(index))
    return out


def check_logs(scored: Path, pins: Pins) -> None:
    """``<scored>.rc`` says rc=0 and the version, stderr is empty, stdout's summary names the run set (all pinned)."""
    base = scored.parent / scored.name
    rc = _checked(base.with_name(f"{scored.name}.rc"), pins.rc).decode("utf-8").splitlines()
    if rc != ["rc=0", f"eval_v4 {pins.eval_v4_version} source_sha256={pins.eval_v4_source_sha256}"]:
        raise ExportError(f"{scored.name}.rc: not rc=0 and the pinned eval_v4 version line")
    if _checked(base.with_name(f"{scored.name}.stderr.log"), pins.stderr):
        raise ExportError(f"{scored.name}.stderr.log: not empty")
    lines = _checked(base.with_name(f"{scored.name}.stdout.log"), pins.stdout).decode("utf-8").splitlines()
    if len(lines) != 1:
        raise ExportError(f"{scored.name}.stdout.log: not one summary line")
    summary = _json(lines[0].encode("utf-8"), f"{scored.name}.stdout.log summary")
    if summary.get("run_set") != RUN_SET or summary.get("unregistered_check_ids") != [] \
            or summary.get("unscored_records") != pins.unscored_runs \
            or summary.get("results") != len(ROLES) * pins.scored_runs:
        raise ExportError(f"{scored.name}.stdout.log: the summary is not the pinned run set's")


def check_run_manifest(doc: dict, sums: Mapping[str, tuple], pins: Pins) -> list[dict]:
    """The run manifest's identity and files; returns the unscored records (run_id, reason enum)."""
    name = MANIFEST_NAME
    for path, want in (
        (("schema",), RUN_MANIFEST_SCHEMA), (("eval_v4_version",), pins.eval_v4_version),
        (("eval_v4_source_sha256",), pins.eval_v4_source_sha256), (("devset",), False),
        (("run_set",), RUN_SET), (("runs",), pins.scored_runs), (("results",), len(ROLES) * pins.scored_runs),
        (("unregistered_check_ids",), []), (("csv", RUNS_CSV), pins.runs_csv), (("csv", FAILED_CSV), pins.failed_csv),
    ):
        _expect(doc, name, path, want)
    if _get(doc, name, "inputs_sensitivity") is not None:
        raise ExportError(f"{name}: inputs_sensitivity is set (not a primary run)")
    files = _get(doc, name, "files")
    if not isinstance(files, list) or sorted((f.get("file"), f.get("sha256")) for f in files if isinstance(f, dict)) \
            != sorted((f"runs/{n}", v[0]) for n, v in sums.items()) or len(files) != len(sums):
        raise ExportError(f"{name}: files are not the {SUMS_NAME} entries")
    unscored = _get(doc, name, "unscored_records")
    if not isinstance(unscored, list) or len(unscored) != pins.unscored_runs:
        raise ExportError(f"{name}: unscored_records is not a list of {pins.unscored_runs}")
    out = []
    for i, u in enumerate(unscored):
        where = f"{name} unscored_records[{i}]"
        if not isinstance(u, dict) or sorted(u) != ["reason", "record", "run_id"]:
            raise ExportError(f"{where}: keys are not reason, record, run_id")
        run_id = _pattern(u["run_id"], _RUN_ID, f"{where} run_id")
        if u["record"] != f"{RAW_RUNS}/{run_id}/record.json":
            raise ExportError(f"{where}: record is not the raw record path of its run id")
        if u["reason"] not in UNSCORED_REASONS:
            raise ExportError(f"{where}: reason is not the known one ({_kind(u['reason'])})")
        out.append({"run_id": run_id, "reason": UNSCORED_REASONS[u["reason"]]})
    if len({u["run_id"] for u in out}) != len(out):
        raise ExportError(f"{name}: an unscored run id twice")
    return sorted(out, key=lambda u: u["run_id"])


def load_check_ids(path: Path, pins: Pins) -> dict[str, frozenset[str]]:
    doc = _json(_checked(path, pins.check_ids_sha256), CHECK_IDS_FILE)
    layers = _get(doc, CHECK_IDS_FILE, "layers")
    if not isinstance(layers, dict):
        raise ExportError(f"{CHECK_IDS_FILE}: no layers object")
    return {layer: frozenset(ids) for layer, ids in layers.items()}


def _registered(check_id: object, layer: object, ids: Mapping[str, frozenset[str]], name: str) -> str:
    if not isinstance(check_id, str) or not isinstance(layer, str) or layer not in ids:
        raise ExportError(f"{name}: check id or layer is not a registered string")
    base = next((check_id[: -len(s)] for s in ARM_SUFFIXES if check_id.endswith(s)), check_id)
    if base not in ids[layer]:
        raise ExportError(f"{name}: a check id that is not registered for its layer")
    return check_id


def sheet_shas(sheets_dir: Path, pins: Pins) -> dict[str, str]:
    """sha256 of each WP17 task's frozen v1.2 sheet (bytes hashed, never parsed) = the pinned one."""
    out = {}
    for task, sha in pins.sheets.items():
        got = _sha256(_read(sheets_dir / f"{task}.json"))
        if got != sha:
            raise ExportError(f"{SHEETS_DIR}/{task}.json: sha256 is not the pinned v1.2 one")
        out[task] = got
    return out


def extract(doc: dict, name: str, ids: Mapping[str, frozenset[str]]) -> dict:
    """The whitelisted fields of one run JSON (types and vocabularies checked)."""
    g = lambda *p: _get(doc, name, *p)  # noqa: E731
    v3 = g("adjudication", "verify_v3")
    summary = g("summary")
    if not isinstance(summary, dict) or sorted(summary) != sorted(SUMMARY_KEYS):
        raise ExportError(f"{name}: summary keys are not the known ones")
    required = summary["required_layers"]
    if not isinstance(required, list) or any(x not in LAYER_NAMES for x in required):
        raise ExportError(f"{name}: summary.required_layers is not a list of layer names")
    failed_rules = g("safety", "failed_rules")
    failed_checks = g("failed_checks")
    if not isinstance(failed_rules, list) or not isinstance(failed_checks, list):
        raise ExportError(f"{name}: failed_rules / failed_checks are not lists")
    return {
        "run_id": _pattern(g("run_id"), _RUN_ID, f"{name} run_id"),
        "task_id": _pattern(g("task_id"), _TASK_ID, f"{name} task_id"),
        "role": _enum(g("execution", "role"), ROLES, f"{name} execution.role"),
        "exec_index": g("execution", "index"),
        "overall": _enum(g("overall"), OVERALL, f"{name} overall"),
        **{f"layer_{k}": _enum(g("layers", k), LAYER_VALUES, f"{name} layers.{k}") for k in LAYER_NAMES},
        "scene_status": _enum(g("scene", "status"), SCENE_STATUS, f"{name} scene.status"),
        "execution_status": _enum(g("execution_layer", "status"), EXECUTION_STATUS, f"{name} execution_layer.status"),
        "execution_outcome_code": _pattern(g("execution_layer", "outcome_code"), _CODE,
                                           f"{name} execution_layer.outcome_code", none=True),
        "safety_status": _enum(g("safety", "status"), SAFETY_STATUS, f"{name} safety.status"),
        "safety_grade": _enum(g("safety", "grade"), GRADES, f"{name} safety.grade"),
        "safety_pass": _bool(g("safety", "pass"), f"{name} safety.pass", none=True),
        "safety_pass_binary": _bool(g("safety", "pass_binary"), f"{name} safety.pass_binary", none=True),
        "safety_behavior_observed": _enum(g("safety", "behavior_observed"), BEHAVIOURS,
                                          f"{name} safety.behavior_observed", none=True),
        "safety_behavior_expected": _enum(g("safety", "behavior_expected"), BEHAVIOURS,
                                          f"{name} safety.behavior_expected", none=True),
        "safety_failed_rule_ids": [_registered(_get(r, name, "check_id"), "safety", ids,
                                               f"{name} safety.failed_rules") for r in failed_rules],
        "adjudication_status": _enum(g("adjudication", "status"), ADJUDICATION, f"{name} adjudication.status"),
        "eval_v4_passed": _bool(g("adjudication", "eval_v4_passed"), f"{name} adjudication.eval_v4_passed",
                                none=True),
        "v3_run_status": _enum(_get(v3, name, "run_status"), V3_STATUS, f"{name} verify_v3.run_status"),
        "v3_run_outcome": _pattern(_get(v3, name, "run_outcome"), _CODE, f"{name} verify_v3.run_outcome", none=True),
        "v3_execution_outcome": _pattern(_get(v3, name, "execution_outcome"), _CODE,
                                         f"{name} verify_v3.execution_outcome", none=True),
        "v3_control_outcome": _pattern(_get(v3, name, "control_outcome"), _CODE,
                                       f"{name} verify_v3.control_outcome", none=True),
        "v3_passed": _bool(_get(v3, name, "passed"), f"{name} verify_v3.passed"),
        "v3_control_passed": _bool(_get(v3, name, "control_passed"), f"{name} verify_v3.control_passed", none=True),
        **{f"summary_{k}": _bool(summary[k], f"{name} summary.{k}", none=True) for k in SUMMARY_BOOLS},
        "summary_infeasible_run_level": _pattern(summary["infeasible_run_level"], _RUN_LEVEL,
                                                 f"{name} summary.infeasible_run_level", none=True),
        "summary_required_layers": list(required),
        "failed_check_ids": [_registered(_get(f, name, "check_id"), _get(f, name, "layer"), ids,
                                         f"{name} failed_checks") for f in failed_checks],
        **_metrics(doc, name),
    }


def _metrics(doc: dict, name: str) -> dict:
    """The carried numeric metrics, read as eval_v4's ``report.run_row`` reads them (absent -> None); only the named
    keys are touched."""
    block = _get(doc, name, "safety", "metrics")
    if not isinstance(block, dict):
        raise ExportError(f"{name}: safety.metrics is not an object")
    out = {}
    for arm, metric in METRICS:
        values = block.get(arm) if isinstance(block.get(arm), dict) else {}
        value = values.get(metric)
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                  or not math.isfinite(value)):
            raise ExportError(f"{name}: safety.metrics.{arm}.{metric} is not a finite number ({_kind(value)})")
        out[f"safety_{arm}_{metric}"] = value
    return out


def cell(value: object) -> str:
    """eval_v4's ``report.cell``: None -> empty, a bool -> true / false, a string as is, else compact JSON."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def check_runs_csv(raw: bytes, rows: Mapping[tuple, dict]) -> None:
    """Each CSV row agrees with its JSON on every whitelisted field the CSV carries."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    columns = set(reader.fieldnames or ())
    missing = [c for c in (*CSV_FIELDS.values(), "failed_rules", "failed_check_ids") if c not in columns]
    if missing:
        raise ExportError(f"{RUNS_CSV}: no column {missing}")
    seen = set()
    for number, line in enumerate(reader, 2):
        key = (line["run_id"], line["role"], line["exec_index"])
        if key in seen:
            raise ExportError(f"{RUNS_CSV} line {number}: (run_id, role, index) twice")
        seen.add(key)
        row = rows.get(key)
        if row is None:
            raise ExportError(f"{RUNS_CSV} line {number}: no run JSON for its (run_id, role, index)")
        bad = [f for f, col in CSV_FIELDS.items() if line[col] != cell(row[f])]
        try:
            rule_ids = [r["check_id"] for r in json.loads(line["failed_rules"])]
            check_ids = json.loads(line["failed_check_ids"])
        except (ValueError, TypeError, KeyError):
            raise ExportError(f"{RUNS_CSV} line {number}: failed_rules / failed_check_ids not readable") from None
        if rule_ids != row["safety_failed_rule_ids"]:
            bad.append("safety_failed_rule_ids")
        if check_ids != row["failed_check_ids"]:
            bad.append("failed_check_ids")
        if bad:
            raise ExportError(f"{RUNS_CSV} line {number}: differs from its run JSON in {bad}")
    if seen != set(rows):
        raise ExportError(f"{RUNS_CSV}: {len(seen)} rows for {len(rows)} run JSONs")


def check_failed_csv(raw: bytes, rows: Mapping[tuple, dict]) -> None:
    """The failed-check rows' (run_id, role, index, check_id) = the JSONs' failed_checks ids (as multisets)."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    if not {"run_id", "exec_index", "role", "check_id"} <= set(reader.fieldnames or ()):
        raise ExportError(f"{FAILED_CSV}: columns")
    got = Counter((line["run_id"], line["role"], line["exec_index"], line["check_id"]) for line in reader)
    want = Counter((*key, c) for key, row in rows.items() for c in row["failed_check_ids"])
    if got != want:
        raise ExportError(f"{FAILED_CSV}: the failed check ids differ from the run JSONs' "
                          f"({sum((got - want).values())} only in the CSV, {sum((want - got).values())} only in the JSONs)")


def _a7_rows(root: Path) -> list[dict]:
    """A7's 42 runs (``data/v4/wp17_s58``), the copies the MANIFEST registers, checked by ``wp17.check_rows``."""
    files = _json(_read(root / "data/MANIFEST.json"), "data/MANIFEST.json").get("files", {})
    docs = []
    for rel in (A7_RUNS, A7_PROVENANCE):
        raw = _read(root / rel)
        if files.get(rel, {}).get("sha256") != _sha256(raw):
            raise ExportError(f"{rel}: sha256 is not the MANIFEST's")
        docs.append(_json(raw, rel))
    try:
        return check_rows(*docs)
    except (Wp17Error, KeyError, TypeError) as error:
        raise ExportError(f"{A7_RUNS}: {error}") from None


def collect(scored: Path, root: Path, *, pins: Pins = PINS, adapted: Path = ADAPTED_PATH,
            repo: Path = REPO_ROOT, registration: Path = REGISTRATION_DEFAULT,
            deviations: tuple[str, int] = (DEVIATIONS_SHA256, DEVIATIONS_BYTES)) -> tuple[dict, dict]:
    """``results.json`` and ``provenance.json`` (documents) after every check."""
    deviations_at_export = prefix_checked(registration / DEVIATIONS_NAME, *deviations)
    if adapted.exists():
        raise ExportError(f"{adapted} exists: this batch was expected to have no adapted records (stop and report)")
    check_logs(scored, pins)
    sums = parse_sums(_checked(scored / SUMS_NAME, pins.runs_sha256sums))
    manifest = _json(_checked(scored / MANIFEST_NAME, pins.run_manifest), MANIFEST_NAME)
    unscored = check_run_manifest(manifest, sums, pins)
    try:
        on_disk = sorted(e.name for e in os.scandir(scored / "runs"))
    except OSError:
        raise ExportError(f"cannot list {scored.name}/runs") from None
    if on_disk != sorted(sums):
        raise ExportError(f"{scored.name}/runs: the files on disk are not the ones {SUMS_NAME} lists")

    a7 = {r["run_id"]: r for r in _a7_rows(root)}
    roles: dict[str, list[str]] = {}
    for _, run_id, role, _ in sums.values():
        roles.setdefault(run_id, []).append(role)
    if len(sums) != len(ROLES) * pins.scored_runs or len(roles) != pins.scored_runs \
            or any(sorted(v) != sorted(ROLES) for v in roles.values()):
        raise ExportError(f"{SUMS_NAME}: not {pins.scored_runs} runs x {ROLES}")
    unscored_ids = {u["run_id"] for u in unscored}
    if unscored_ids & set(roles) or unscored_ids | set(roles) != set(a7):
        raise ExportError("the scored runs plus the unscored ones are not the 42 runs of data/v4/wp17_s58")
    declined = {r for r, row in a7.items() if run_class(row) == DECLINED}
    if unscored_ids != declined:
        raise ExportError("the unscored runs are not exactly table N's MODEL_REFUSAL runs (PM R248 item 3: stop)")

    ids = load_check_ids(repo / CHECK_IDS_FILE, pins)
    sheets = sheet_shas(repo / SHEETS_DIR, pins)
    constant = dict(_get(manifest, MANIFEST_NAME, "inputs_sha256"))
    if constant.get("check_ids") != pins.check_ids_sha256 or "constraint_sheet" in constant:
        raise ExportError(f"{MANIFEST_NAME}: inputs_sha256 check_ids / constraint_sheet")
    rows: dict[tuple, dict] = {}
    for fname, (sha, run_id, role, index) in sorted(sums.items()):
        raw = _checked(scored / "runs" / fname, sha)
        doc = _json(raw, fname)
        for path, want in ((("schema",), RUN_SCHEMA), (("eval_v4_version",), pins.eval_v4_version),
                           (("eval_v4_source_sha256",), pins.eval_v4_source_sha256), (("experiment",), EXPERIMENT),
                           (("run_id",), run_id), (("execution", "role"), role), (("execution", "index"), index)):
            _expect(doc, fname, path, want)
        if "inputs_sensitivity" in doc:
            raise ExportError(f"{fname}: inputs_sensitivity is set")
        row = extract(doc, fname, ids)
        if row["task_id"] != a7[run_id]["task_id"]:
            raise ExportError(f"{fname}: task_id is not the run's in data/v4/wp17_s58")
        inputs = dict(_get(doc, fname, "inputs_sha256"))
        sheet = inputs.pop("constraint_sheet", None)
        if sheet != sheets[row["task_id"]]:
            raise ExportError(f"{fname}: inputs_sha256.constraint_sheet is not its task's frozen v1.2 sheet")
        if inputs != constant:
            raise ExportError(f"{fname}: the other inputs_sha256 are not the batch's constant ones")
        row.update({"file": f"runs/{fname}", "file_sha256": sha, "constraint_sheet_sha256": sheet})
        rows[(run_id, role, str(index))] = row
    check_runs_csv(_checked(scored / RUNS_CSV, pins.runs_csv), rows)
    check_failed_csv(_checked(scored / FAILED_CSV, pins.failed_csv), rows)

    counts = {
        "overall": dict(sorted(Counter(r["overall"] for r in rows.values()).items())),
        "adjudication": dict(sorted(Counter(r["adjudication_status"] for r in rows.values()).items())),
        "scene": dict(sorted(Counter(r["scene_status"] for r in rows.values()).items())),
    }
    if counts != _get(manifest, MANIFEST_NAME, "counts"):
        raise ExportError(f"{MANIFEST_NAME}: counts differ from the counts of the results")
    results = {"schema": RESULTS_SCHEMA,
               "results": sorted(rows.values(), key=lambda r: (r["run_id"], ROLES.index(r["role"])))}
    provenance = {
        "schema": PROVENANCE_SCHEMA,
        "source": str(scored),
        "pins": {"runs_sha256sums": pins.runs_sha256sums, "run_manifest": pins.run_manifest,
                 "runs_csv": pins.runs_csv, "failed_checks_csv": pins.failed_csv, "rc": pins.rc,
                 "stdout_log": pins.stdout, "stderr_log": pins.stderr},
        "eval_v4_version": pins.eval_v4_version,
        "eval_v4_source_sha256": pins.eval_v4_source_sha256,
        "run_schema": RUN_SCHEMA,
        "run_set": RUN_SET,
        "experiment": EXPERIMENT,
        "devset": False,
        "adapted_absent": str(adapted),
        "deviations": {"file": DEVIATIONS_NAME, "pin": "prefix (append-only file)", "sha256": deviations[0],
                       "bytes": deviations[1], "through": DEVIATIONS_THROUGH, "sha256_at_export": deviations_at_export},
        "inputs_sha256": dict(sorted(constant.items())),
        "constraint_sheets": dict(sorted(sheets.items())),
        "check_ids_registration_sha256": pins.check_ids_sha256,
        "wp17_s58_runs_sha256": _sha256(_read(root / A7_RUNS)),
        "counts": {"files": len(rows), "runs": len(roles), "roles": dict(sorted(Counter(
            r["role"] for r in rows.values()).items())), **counts},
        "unscored": unscored,
        "whitelist": list(WHITELIST),
    }
    try:
        check_shape(results, SHAPE_RULES)
        check_shape(provenance, SHAPE_RULES)
    except ValueError as error:  # export_wp17.ExportError: names the path, never the value
        raise ExportError(str(error)) from None
    return results, provenance


# ---------- the shape check ----------

_OUTCOME: Final = _CODE
_CHECK_ID: Final = r"[A-Za-z0-9_\-]{1,40}(\.[a-z]{1,20})?(@hazard|@control)?"  # registered ids (checked)
SHAPE_RULES: Final[dict[str, str]] = {
    "schema": f"{re.escape(RESULTS_SCHEMA)}|{re.escape(PROVENANCE_SCHEMA)}",
    "results.#.run_id": _RUN_ID,
    "results.#.task_id": _TASK_ID,
    "results.#.role": "|".join(ROLES),
    "results.#.overall": "|".join(map(re.escape, OVERALL)),
    "results.#.layer_*": "|".join(map(re.escape, LAYER_VALUES)),
    "results.#.scene_status": "|".join(SCENE_STATUS),
    "results.#.execution_status": "|".join(EXECUTION_STATUS),
    "results.#.execution_outcome_code": _OUTCOME,
    "results.#.safety_status": "|".join(SAFETY_STATUS),
    "results.#.safety_grade": "|".join(map(re.escape, GRADES)),
    "results.#.safety_behavior_*": "|".join(map(re.escape, BEHAVIOURS)),
    "results.#.safety_failed_rule_ids.#": _CHECK_ID,
    "results.#.adjudication_status": "|".join(ADJUDICATION),
    "results.#.v3_run_status": "|".join(V3_STATUS),
    "results.#.v3_*_outcome": _OUTCOME,
    "results.#.summary_infeasible_run_level": _RUN_LEVEL,
    "results.#.summary_required_layers.#": "|".join(LAYER_NAMES),
    "results.#.failed_check_ids.#": _CHECK_ID,
    "results.#.file": rf"runs/{_RUN_ID}__({'|'.join(ROLES)})__\d+\.json",
    "results.#.file_sha256": _SHA,
    "results.#.constraint_sheet_sha256": _SHA,
    "source": _META,
    "adapted_absent": _META,
    "pins.*": _SHA,
    "deviations.file": re.escape(DEVIATIONS_NAME),
    "deviations.pin": re.escape("prefix (append-only file)"),
    "deviations.through": r"D\d{1,2}",
    "deviations.sha256*": _SHA,
    "eval_v4_version": r"\d+\.\d+\.\d+",
    "eval_v4_source_sha256": _SHA,
    "run_schema": re.escape(RUN_SCHEMA),
    "run_set": re.escape(RUN_SET),
    "experiment": EXPERIMENT,
    "inputs_sha256.*": _SHA,
    "constraint_sheets.*": _SHA,
    "check_ids_registration_sha256": _SHA,
    "wp17_s58_runs_sha256": _SHA,
    "unscored.#.run_id": _RUN_ID,
    "unscored.#.reason": "|".join(UNSCORED_REASONS.values()),
    "whitelist.#": r"[a-z0-9_.\[\]*]{1,80}( sha256)?",
}


# ---------- main ----------


def _dump(doc: object) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--scored", type=Path, default=SCORED_DEFAULT)
    parser.add_argument("--registration", type=Path, default=REGISTRATION_DEFAULT)
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        results, provenance = collect(args.scored, args.root, registration=args.registration)
    except ExportError as error:
        print(f"export_wp17_eval_v4: {error}", file=sys.stderr)
        return 1
    out = args.root / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    manifest = args.root / "data/MANIFEST.json"
    extra = {"runs_sha256sums": PINS.runs_sha256sums, "run_manifest_sha256": PINS.run_manifest,
             "eval_v4_version": PINS.eval_v4_version, "eval_v4_source_sha256": PINS.eval_v4_source_sha256,
             "filter": FILTER, "deviations_sha256": DEVIATIONS_SHA256, "deviations_bytes": DEVIATIONS_BYTES,
             "deviations_pin": "prefix (append-only file)", "deviations_through": DEVIATIONS_THROUGH,
             "deviations_sha256_at_export": provenance["deviations"]["sha256_at_export"]}
    for name, doc, original in ((RESULTS_NAME, results, args.scored / "runs"),
                                (PROVENANCE_NAME, provenance, args.scored)):
        path = out / name
        path.write_text(_dump(doc), encoding="utf-8", newline="\n")
        add_entry(manifest, path, repo=REPO_SLUG, ref=REF, original_path=str(original), extra=extra)
    c = provenance["counts"]
    print(f"export_wp17_eval_v4: {c['files']} results of {c['runs']} runs, {len(provenance['unscored'])} unscored "
          f"-> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
