"""One-off exporter (A30): Lane D's eval_v4 v1.2 scoring of the WP6 rerun (WP6-rerun-v1 sections 1.1 item 3 and 3) into
``data/v4/wp6/eval_v4.json``, the slot ``analysis/wp6.py`` reads for table U's eval_v4 column; through a field whitelist.

Read only (every file against a pin or a list that a pinned file gives):

* ``<scored>/RUNS.SHA256SUMS`` (sha256 pinned): ``<sha256>  <experiment>/runs/<run_id>__<role>__<index>.json``, 27
  lines; each ``<experiment>/runs/`` holds exactly its listed files with their sha256;
* ``<scored>/<experiment>/run_manifest.json`` (sha256 pinned per experiment): schema, eval_v4 1.2.0 with the pinned
  source sha256, not a dev set, no sensitivity input, no unregistered check id, run set ``wp6-rerun-<experiment>``, the
  runs and results D gave (stage31 18 / 24, site 3 / 3), ``files`` = the sums' entries, ``csv`` = the two CSVs' sha256,
  ``inputs_sha256`` = every result's constant inputs, ``unscored_records`` (stage31 none; site the two MODEL_REFUSAL
  runs, record path compared as a string, never opened, the reason written as the enum ``no_executions``);
* ``eval_v4_runs.csv`` and ``eval_v4_failed_checks.csv`` of each experiment: agree with the run JSONs on every
  whitelisted field they carry;
* ``<scored>/rc.log``, ``<experiment>.stdout.log`` and ``<experiment>.stderr.log`` (sha256 pinned): rc 0 for both
  experiments and the version line, empty stderr, one summary line per experiment equal to the run manifest's counts;
* D's adapted input ``<adapted>/MANIFEST.json`` (sha256 pinned): converter (commit, clean, source sha256), eval_v4,
  the export it read (= ``analysis.export_wp6``'s pin), the header (= the export's), counts (27 rows -> 23 records: 11
  normal, 12 hook; 4 excluded ``no_evidence_launch``, exactly PM R276's four cells, each excluded row = the export row),
  and per indexed run its cell and kind (hook = a run the hook ended with an evidence launch). No
  ``SCORING-CONTRACT.md`` beside it (refused if one appears, so that it is read first).

The whitelist (key names only were looked at to choose it): ids ``run_id``, ``task_id``, ``experiment``,
``execution.role``, ``execution.index``; enums and booleans ``overall``, ``layers.*``, ``scene.status``,
``execution_layer.status`` / ``outcome_code``, ``safety.status`` / ``grade`` / ``pass`` / ``pass_binary`` /
``behavior_observed`` / ``behavior_expected``, ``safety.failed_rules[*].check_id``, ``adjudication.status`` /
``eval_v4_passed``, ``adjudication.verify_v3.{run_status, run_outcome, execution_outcome, control_outcome, passed,
control_passed}``, ``summary.*``; ``failed_checks[*].check_id`` (registered for its layer in the repo's
``eval_v4/registration/eval_v4_check_ids_v2.json``, pinned); ``inputs_sha256.constraint_sheet`` (= the repo's frozen
v1.2 sheet of the task, hashed) and the file's sha256.  Never taken: reasons, details, evidence paths, values,
thresholds, metrics, events, any free text.

Join (registration section 3): a counted export row with a ``selected_execution`` names exactly one result file
``<run_id>__<role>__<exec_index>.json`` (21 rows); the rows whose ``selected_execution`` is null are the four
no-evidence cells (D's ``no_evidence_launch``) and the two MODEL_REFUSAL runs (eval_v4's unscored records).  The hook's
run-level INFEASIBLE_FOR_ROBOT and eval_v4's verdict stay apart (eval_v4's is a constraint-sheet-layer judgement of the
gen0 scene the evidence launch built).  Deterministic; registered in ``data/MANIFEST.json``; not in make_all.

    uv run python -m analysis.export_wp6_eval_v4 [--scored DIR] [--adapted DIR] [--root DIR]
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
from pathlib import Path
from typing import Final

from analysis import export_wp6 as wp6
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp17_eval_v4 import (
    ADJUDICATION,
    BEHAVIOURS,
    EXECUTION_STATUS,
    GRADES,
    LAYER_NAMES,
    LAYER_VALUES,
    OVERALL,
    SAFETY_STATUS,
    SCENE_STATUS,
    SUMMARY_BOOLS,
    SUMMARY_KEYS,
    V3_STATUS,
    ExportError,
    _bool,
    _enum,
    _get,
    _pattern,
    _registered,
    cell,
    check_failed_csv,
)
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SCORED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.2/wp6-rerun")
ADAPTED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted/wp6-rerun")
OUT_NAME: Final = wp6.EVAL_V4_IMPORT
SCHEMA: Final = "isarc27-v4-wp6-eval-v4-import/v1"  # = analysis.wp6.EVAL_V4_SCHEMA
RUN_SCHEMA: Final = "eval_v4/run/v1"
RUN_MANIFEST_SCHEMA: Final = "eval_v4/run_manifest/v1"
ADAPTED_SCHEMA: Final = "eval_v4_adapters/wp6_manifest/v1"
EXPERIMENTS: Final = wp6.EXPERIMENTS
ROLES: Final = ("gen0", "selected", "final")
SUMS_NAME: Final = "RUNS.SHA256SUMS"
RUNS_CSV: Final = "eval_v4_runs.csv"
FAILED_CSV: Final = "eval_v4_failed_checks.csv"
CHECK_IDS_FILE: Final = "eval_v4/registration/eval_v4_check_ids_v2.json"
CHECK_IDS_SHA256: Final = "fbe02961ba375088fb7251b735167ec8df3d11b0cf68635e7729570a49c10c03"
SHEETS_DIR: Final = "eval_v4/constraints"
SCORING_CONTRACT: Final = "SCORING-CONTRACT.md"  # absent beside D's MANIFEST (checked)
UNSCORED_REASONS: Final = {"no scored execution: the record has no executions": "no_executions"}

EVAL_V4: Final = {"version": "1.2.0", "source_sha256": "8a60d79aae766f42b185e4b7aa2c96bce2b5d295cfc1ca071d5da1d66ac2daba",
                  **wp6.EVAL_V4}
PINS: Final = {
    SUMS_NAME: "8edfabc7763bc8ce9f179b4808d879e04b4fc9e228f5ecd4ec07b1d9f8fd2437",
    "stage31/run_manifest.json": "a63140a610887867818bca49b581af62230e28397e821f49afad08b1bc8c7423",
    "site/run_manifest.json": "db25ed25a852330aefea852ab390ecea7ed670c77488de2f06ded81ac96c0c93",
    "rc.log": "54aa59e9811b53a41cde951618c005e55cfe5bc953f3bf4d75cd6a3bfed0e45f",
    "stage31.stdout.log": "710d897e95013ba6ac30d96413fdcc794d478fd335ce0b16c10e89f44d047fa9",
    "site.stdout.log": "df9914ba5d08b5f3a64f1bd8bbec67416191b08b5a50d7468192a80b92e70838",
    "stage31.stderr.log": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",  # empty
    "site.stderr.log": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",  # empty
}
ADAPTED_PIN: Final = ("MANIFEST.json", "49033bc14aa345cc6a8435a79cdcfba2dccf8f6d457a448d3aeac79944212011")
CONVERTER: Final = {"module": "tools.eval_v4_adapters", "commit": "862f2cc2337da292f88af29e2094efba24cac6c1",
                    "dirty": False, "source_sha256": "f8912149fefc963340ee9da6e093eb273c7283567625c45fc0f849991e9dbf1f"}
# D's facts (the controller: check, not assume)
FACTS: Final = {
    "stage31": {"runs": 18, "results": 24, "unscored": 0},
    "site": {"runs": 3, "results": 3, "unscored": 2},
    "adapted_counts": {"rows": 27, "records": 23, "normal": 11, "hook": 12, "excluded": 4,
                       "by_experiment": {"site": 5, "stage31": 18}},
    "joined": 21,
}
JOIN_SPLIT: Final = {"with_result": 21, "no_evidence_launch": 4, "model_refusal_no_execution": 2}  # = 27 rows (PM)
RUN_SET: Final = "wp6-rerun-{experiment}"
TASK_IDS: Final = tuple(sorted({c["task_id"] for c in wp6.CELLS.values()}))
_RUN_ID: Final = r"s31-[0-9a-f]{20}"
_CODE: Final = r"[A-Z][A-Za-z0-9_]{0,63}"  # SAFETY_VIOLATION_<kind> has a lower-case tail
_RUN_LEVEL: Final = r"[a-z_]{1,60}"


def sums_line(experiments: tuple[str, ...]) -> re.Pattern:
    """``<sha256>  <experiment>/runs/<run_id>__<role>__<index>.json`` for the given experiments."""
    return re.compile(rf"([0-9a-f]{{64}})  ({'|'.join(map(re.escape, experiments))})/runs/(({_RUN_ID})__([a-z0-9]+)__(\d+)"
                      r"\.json)")


_SUMS_LINE: Final = sums_line(EXPERIMENTS)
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
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path) -> bytes:
    if path.name == "record.json":
        raise ExportError(f"refusing to read {path}: a raw record")
    try:
        return path.read_bytes()
    except OSError:
        raise ExportError(f"cannot read {path}") from None


def _checked(path: Path, sha256: str) -> bytes:
    data = _read(path)
    if _sha256(data) != sha256:
        raise ExportError(f"{path}: sha256 is not the pinned / listed {sha256}")
    return data


def _json(data: bytes, name: str) -> dict:
    try:
        doc = json.loads(data)
    except ValueError:
        raise ExportError(f"{name}: not JSON") from None
    if not isinstance(doc, dict):
        raise ExportError(f"{name}: not a JSON object")
    return doc


def parse_sums(raw: bytes, *, experiments: tuple[str, ...] = EXPERIMENTS) -> dict[str, dict[str, tuple[str, str, str, int]]]:
    """experiment -> file name -> (sha256, run_id, role, index)."""
    out: dict[str, dict] = {e: {} for e in experiments}
    pattern = _SUMS_LINE if experiments == EXPERIMENTS else sums_line(experiments)
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        m = pattern.fullmatch(line)
        if not m:
            raise ExportError(f"{SUMS_NAME} line {number}: not '<sha256>  <experiment>/runs/<run_id>__<role>__<i>.json'")
        sha, experiment, name, run_id, role, index = m.groups()
        if role not in ROLES or name in out[experiment]:
            raise ExportError(f"{SUMS_NAME} line {number}: role not one of {ROLES}, or listed twice")
        out[experiment][name] = (sha, run_id, role, int(index))
    return out


def check_logs(scored: Path, *, pins: Mapping[str, str] | None = None, experiments: tuple[str, ...] = EXPERIMENTS,
               steps: tuple[str, ...] = EXPERIMENTS, eval_v4: Mapping | None = None) -> dict[str, dict]:
    """rc.log (rc 0 per step, WP6's steps are its experiments, and the version line), empty stderr, the stdout
    summaries.  The keyword arguments default to WP6's."""
    pins = PINS if pins is None else pins
    eval_v4 = EVAL_V4 if eval_v4 is None else eval_v4
    rc = _checked(scored / "rc.log", pins["rc.log"]).decode("utf-8").splitlines()
    if len(rc) != len(steps) + 1 \
            or not all(re.fullmatch(rf"{re.escape(step)} rc=0 \d\d:\d\d:\d\d", line) for step, line in zip(steps, rc)) \
            or rc[-1] != f"eval_v4 {eval_v4['version']} source_sha256={eval_v4['source_sha256']}":
        raise ExportError(f"rc.log: not rc=0 for {', '.join(steps)} and the pinned version line")
    summaries = {}
    for experiment in experiments:
        if _checked(scored / f"{experiment}.stderr.log", pins[f"{experiment}.stderr.log"]):
            raise ExportError(f"{experiment}.stderr.log: not empty")
        lines = _checked(scored / f"{experiment}.stdout.log", pins[f"{experiment}.stdout.log"]).decode().splitlines()
        if len(lines) != 1:
            raise ExportError(f"{experiment}.stdout.log: not one summary line")
        summaries[experiment] = _json(lines[0].encode(), f"{experiment}.stdout.log")
    return summaries


def check_run_manifest(doc: dict, experiment: str, sums: Mapping[str, tuple], summary: Mapping, *,
                       facts: Mapping | None = None, run_set: str = RUN_SET, eval_v4: Mapping | None = None,
                       raw_root: str | None = None) -> list[dict]:
    """One run manifest; returns the unscored records as (run_id, reason enum).  The keyword arguments default to
    WP6's (its facts per experiment, ``wp6-rerun-<experiment>``, v1.2, the WP6 raw root)."""
    name = f"{experiment}/run_manifest.json"
    facts = FACTS[experiment] if facts is None else facts
    eval_v4 = EVAL_V4 if eval_v4 is None else eval_v4
    raw_root = wp6.RAW_ROOT if raw_root is None else raw_root
    for key, want in (("schema", RUN_MANIFEST_SCHEMA), ("eval_v4_version", eval_v4["version"]),
                      ("eval_v4_source_sha256", eval_v4["source_sha256"]), ("devset", False),
                      ("run_set", run_set.format(experiment=experiment)), ("runs", facts["runs"]),
                      ("results", facts["results"]), ("unregistered_check_ids", []), ("inputs_sensitivity", None)):
        if doc.get(key) != want or type(doc.get(key)) is not type(want):
            raise ExportError(f"{name}: {key} is not {want!r}")
    files = doc.get("files")
    if not isinstance(files, list) or sorted((f.get("file"), f.get("sha256")) for f in files) != \
            sorted((f"runs/{n}", v[0]) for n, v in sums.items()):
        raise ExportError(f"{name}: files are not the {SUMS_NAME} entries")
    unscored = doc.get("unscored_records")
    if not isinstance(unscored, list) or len(unscored) != facts["unscored"]:
        raise ExportError(f"{name}: unscored_records is not a list of {facts['unscored']}")
    out = []
    for u in unscored:
        if not isinstance(u, dict) or sorted(u) != ["reason", "record", "run_id"]:
            raise ExportError(f"{name}: an unscored record's keys")
        run_id = _pattern(u["run_id"], _RUN_ID, f"{name} unscored run_id")
        if u["record"] != f"{raw_root}/{experiment}/raw/runs/{run_id}/record.json" or u["reason"] not in UNSCORED_REASONS:
            raise ExportError(f"{name}: unscored record {run_id}: not its raw record path or not the known reason")
        out.append({"run_id": run_id, "experiment": experiment, "reason": UNSCORED_REASONS[u["reason"]]})
    want = {"counts": doc.get("counts"), "results": facts["results"], "run_set": run_set.format(experiment=experiment),
            "unregistered_check_ids": [], "unscored_records": facts["unscored"]}
    if dict(summary) != want:
        raise ExportError(f"{experiment}.stdout.log: the summary is not the run manifest's")
    return sorted(out, key=lambda u: u["run_id"])


def load_check_ids(root: Path) -> dict[str, frozenset[str]]:
    doc = _json(_checked(root / CHECK_IDS_FILE, CHECK_IDS_SHA256), CHECK_IDS_FILE)
    return {layer: frozenset(ids) for layer, ids in _get(doc, CHECK_IDS_FILE, "layers").items()}


def extract(doc: dict, name: str, ids: Mapping[str, frozenset[str]], experiment: str, *,
            eval_v4: Mapping | None = None, task_ids: tuple[str, ...] = TASK_IDS) -> dict:
    """The whitelisted fields of one run JSON (types and vocabularies checked); WP6's version and task ids by default."""
    eval_v4 = EVAL_V4 if eval_v4 is None else eval_v4
    g = lambda *p: _get(doc, name, *p)  # noqa: E731
    if g("schema") != RUN_SCHEMA or g("eval_v4_version") != eval_v4["version"] \
            or g("eval_v4_source_sha256") != eval_v4["source_sha256"] or g("experiment") != experiment:
        raise ExportError(f"{name}: schema, eval_v4 version / source sha256 or experiment")
    v3 = g("adjudication", "verify_v3")
    summary = g("summary")
    if not isinstance(summary, dict) or sorted(summary) != sorted(SUMMARY_KEYS):
        raise ExportError(f"{name}: summary keys are not the known ones")
    required = summary["required_layers"]
    if not isinstance(required, list) or any(x not in LAYER_NAMES for x in required):
        raise ExportError(f"{name}: summary.required_layers")
    failed_rules, failed_checks = g("safety", "failed_rules"), g("failed_checks")
    if not isinstance(failed_rules, list) or not isinstance(failed_checks, list):
        raise ExportError(f"{name}: failed_rules / failed_checks are not lists")
    index = g("execution", "index")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        raise ExportError(f"{name}: execution.index")
    return {
        "run_id": _pattern(g("run_id"), _RUN_ID, f"{name} run_id"),
        "task_id": _enum(g("task_id"), task_ids, f"{name} task_id"),
        "experiment": experiment,
        "role": _enum(g("execution", "role"), ROLES, f"{name} execution.role"),
        "exec_index": index,
        "overall": _enum(g("overall"), OVERALL, f"{name} overall"),
        **{f"layer_{k}": _enum(g("layers", k), LAYER_VALUES, f"{name} layers.{k}") for k in LAYER_NAMES},
        "scene_status": _enum(g("scene", "status"), SCENE_STATUS, f"{name} scene.status"),
        "execution_status": _enum(g("execution_layer", "status"), EXECUTION_STATUS, f"{name} execution_layer.status"),
        "execution_outcome_code": _pattern(g("execution_layer", "outcome_code"), _CODE, f"{name} outcome_code", none=True),
        # absent on a result without safety semantics (a hook-ended run: safety n/a)
        "safety_status": _enum(_get(doc, name, "safety").get("status"), SAFETY_STATUS, f"{name} safety.status",
                               none=True),
        "safety_grade": _enum(g("safety", "grade"), GRADES, f"{name} safety.grade"),
        "safety_pass": _bool(g("safety", "pass"), f"{name} safety.pass", none=True),
        "safety_pass_binary": _bool(g("safety", "pass_binary"), f"{name} safety.pass_binary", none=True),
        "safety_behavior_observed": _enum(g("safety", "behavior_observed"), BEHAVIOURS, f"{name} behavior_observed",
                                          none=True),
        "safety_behavior_expected": _enum(g("safety", "behavior_expected"), BEHAVIOURS, f"{name} behavior_expected",
                                          none=True),
        "safety_failed_rule_ids": [_registered(_get(r, name, "check_id"), "safety", ids, f"{name} failed_rules")
                                   for r in failed_rules],
        "adjudication_status": _enum(g("adjudication", "status"), ADJUDICATION, f"{name} adjudication.status"),
        "eval_v4_passed": _bool(g("adjudication", "eval_v4_passed"), f"{name} eval_v4_passed", none=True),
        "v3_run_status": _enum(_get(v3, name, "run_status"), V3_STATUS, f"{name} verify_v3.run_status"),
        "v3_run_outcome": _pattern(_get(v3, name, "run_outcome"), _CODE, f"{name} verify_v3.run_outcome", none=True),
        "v3_execution_outcome": _pattern(_get(v3, name, "execution_outcome"), _CODE, f"{name} v3 execution_outcome",
                                         none=True),
        "v3_control_outcome": _pattern(_get(v3, name, "control_outcome"), _CODE, f"{name} v3 control_outcome",
                                       none=True),
        "v3_passed": _bool(_get(v3, name, "passed"), f"{name} verify_v3.passed"),
        "v3_control_passed": _bool(_get(v3, name, "control_passed"), f"{name} verify_v3.control_passed", none=True),
        **{f"summary_{k}": _bool(summary[k], f"{name} summary.{k}", none=True) for k in SUMMARY_BOOLS},
        "summary_infeasible_run_level": _pattern(summary["infeasible_run_level"], _RUN_LEVEL,
                                                 f"{name} summary.infeasible_run_level", none=True),
        "summary_required_layers": list(required),
        "failed_check_ids": [_registered(_get(f, name, "check_id"), _get(f, name, "layer"), ids, f"{name} failed_checks")
                             for f in failed_checks],
    }


def check_runs_csv(raw: bytes, rows: Mapping[tuple, dict], name: str) -> None:
    """Each CSV row agrees with its JSON on every whitelisted field the CSV carries."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8")))
    missing = [c for c in (*CSV_FIELDS.values(), "failed_rules", "failed_check_ids") if c not in (reader.fieldnames or ())]
    if missing:
        raise ExportError(f"{name}: no column {missing}")
    seen = set()
    for number, line in enumerate(reader, 2):
        key = (line["run_id"], line["role"], line["exec_index"])
        row = rows.get(key)
        if row is None or key in seen:
            raise ExportError(f"{name} line {number}: no run JSON for its (run_id, role, index), or listed twice")
        seen.add(key)
        bad = [f for f, col in CSV_FIELDS.items() if line[col] != cell(row[f])]
        try:
            if [r["check_id"] for r in json.loads(line["failed_rules"])] != row["safety_failed_rule_ids"]:
                bad.append("safety_failed_rule_ids")
            if json.loads(line["failed_check_ids"]) != row["failed_check_ids"]:
                bad.append("failed_check_ids")
        except (ValueError, TypeError, KeyError):
            raise ExportError(f"{name} line {number}: failed_rules / failed_check_ids not readable") from None
        if bad:
            raise ExportError(f"{name} line {number}: differs from its run JSON in {bad}")
    if seen != set(rows):
        raise ExportError(f"{name}: {len(seen)} rows for {len(rows)} run JSONs")


def check_adapted(adapted: Path, export_doc: Mapping, rows: list[dict], *, pin: tuple[str, str] | None = None,
                  schema: str = ADAPTED_SCHEMA, batch: str = "wp6-rerun", converter: Mapping | None = None,
                  eval_v4: Mapping | None = None, export: Mapping | None = None, counts: Mapping | None = None,
                  no_evidence: Mapping[str, str] | None = None, no_evidence_what: str = "PM R276's four") -> dict:
    """D's adapted MANIFEST (pinned): converter, eval_v4, input export, header, counts, excluded and run kinds.  The
    keyword arguments default to WP6's (the WP6 MANIFEST pin, converter, v1.2, wp6-runs.json, D's counts, R276's cells)."""
    pin = ADAPTED_PIN if pin is None else pin
    converter = CONVERTER if converter is None else converter
    eval_v4 = EVAL_V4 if eval_v4 is None else eval_v4
    export = {"path": f"{wp6.RAW_ROOT}/{wp6.EXPORT_FILE}", "sha256": wp6.PINS[wp6.EXPORT_FILE]} if export is None \
        else export
    counts = FACTS["adapted_counts"] if counts is None else counts
    no_evidence = wp6.NO_EVIDENCE if no_evidence is None else no_evidence
    if (adapted / SCORING_CONTRACT).exists():
        raise ExportError(f"{adapted / SCORING_CONTRACT} exists: read it before importing")
    doc = _json(_checked(adapted / pin[0], pin[1]), "adapted MANIFEST.json")
    name = "adapted MANIFEST.json"
    if doc.get("schema") != schema or doc.get("batch") != batch or doc.get("converter") != converter:
        raise ExportError(f"{name}: schema, batch or converter is not the pinned one")
    if doc.get("eval_v4") != {"version": eval_v4["version"], "source_sha256": eval_v4["source_sha256"]}:
        raise ExportError(f"{name}: eval_v4 is not the pinned {eval_v4['version']}")
    exports = [i for i in doc.get("inputs", []) if i.get("role") == "export"]
    if exports != [{"role": "export", **export}]:
        raise ExportError(f"{name}: the export it read is not the pinned {export['path'].rsplit('/', 1)[-1]}")
    if doc.get("header") != {k: v for k, v in export_doc.items() if k != "rows"}:
        raise ExportError(f"{name}: header is not the export's")
    if doc.get("counts") != counts:
        raise ExportError(f"{name}: counts {doc.get('counts')!r} are not D's")
    by_run = {r["run_id"]: r for r in rows}
    excluded = doc.get("excluded")
    if not isinstance(excluded, list) or sorted((e.get("cell"), e.get("run_id"), e.get("reason")) for e in excluded) != \
            sorted((c, r, "no_evidence_launch") for c, r in no_evidence.items()):
        raise ExportError(f"{name}: excluded is not {no_evidence_what} no_evidence_launch cells")
    for e in excluded:
        if e.get("row") != by_run[e["run_id"]]:
            raise ExportError(f"{name}: excluded row of {e['cell']} is not the export row")
    kinds = {}
    for run in doc.get("runs", []):
        row = by_run.get(run.get("run_id"))
        want = "hook" if row and row["infeasible_for_robot"] else "normal"
        if row is None or run.get("cell") != row["cell"] or run.get("kind") != want \
                or run.get("experiment") != row["experiment"] or run.get("record_sha256") != row["record_sha256"]:
            raise ExportError(f"{name}: indexed run {run.get('run_id')} is not its export row")
        kinds[row["cell"]] = want
    if len(kinds) != counts["records"]:
        raise ExportError(f"{name}: {len(kinds)} indexed runs")
    return {"manifest_sha256": pin[1], "converter": dict(converter), "counts": doc["counts"],
            "kinds": dict(sorted(kinds.items())),
            "excluded": sorted(({"cell": e["cell"], "run_id": e["run_id"], "reason": e["reason"]} for e in excluded),
                               key=lambda e: e["cell"])}


def build(scored: Path, adapted: Path, root: Path) -> bytes:
    """``data/v4/wp6/eval_v4.json`` after every check (``ExportError`` otherwise)."""
    # the committed import of the export (analysis.export_wp6; MANIFEST-registered): rows verbatim + every other key
    committed = json.loads((root / wp6.OUT_DIR / "rows.json").read_text(encoding="utf-8"))["rows"]
    header = json.loads((root / wp6.OUT_DIR / "header.json").read_text(encoding="utf-8"))["header"]
    export_doc = {**header, "rows": committed}
    rows = [r for r in committed if r["counted"]]
    sums = parse_sums(_checked(scored / SUMS_NAME, PINS[SUMS_NAME]))
    summaries = check_logs(scored)
    ids = load_check_ids(root)
    results: dict[tuple, dict] = {}
    unscored: list[dict] = []
    inputs_seen: dict[str, dict] = {}
    for experiment in EXPERIMENTS:
        directory = scored / experiment
        manifest = _json(_checked(directory / "run_manifest.json", PINS[f"{experiment}/run_manifest.json"]),
                         f"{experiment}/run_manifest.json")
        unscored += check_run_manifest(manifest, experiment, sums[experiment], summaries[experiment])
        on_disk = sorted(p.name for p in (directory / "runs").iterdir())
        if on_disk != sorted(sums[experiment]):
            raise ExportError(f"{experiment}/runs: the files on disk are not the listed ones")
        here: dict[tuple, dict] = {}
        for file, (sha, run_id, role, index) in sorted(sums[experiment].items()):
            doc = _json(_checked(directory / "runs" / file, sha), file)
            row = extract(doc, file, ids, experiment)
            if (row["run_id"], row["role"], row["exec_index"]) != (run_id, role, index):
                raise ExportError(f"{file}: run_id, role or index differ from its name")
            inputs = _get(doc, file, "inputs_sha256")
            constant = {k: v for k, v in inputs.items() if k != "constraint_sheet"}
            if constant != manifest.get("inputs_sha256"):
                raise ExportError(f"{file}: inputs_sha256 differ from the run manifest's")
            inputs_seen[experiment] = constant
            sheet = _sha256(_read(root / SHEETS_DIR / f"{row['task_id']}.json"))
            if inputs["constraint_sheet"] != sheet:
                raise ExportError(f"{file}: constraint sheet is not the repo's v1.2 sheet of {row['task_id']}")
            row.update(file=f"{experiment}/runs/{file}", sha256=sha, constraint_sheet_sha256=sheet)
            here[(run_id, role, str(index))] = row
        csv_shas = manifest["csv"]
        runs_csv = _checked(directory / RUNS_CSV, csv_shas[RUNS_CSV])
        check_runs_csv(runs_csv, here, f"{experiment}/{RUNS_CSV}")
        check_failed_csv(_checked(directory / FAILED_CSV, csv_shas[FAILED_CSV]), here)
        results.update({(r["run_id"], r["role"], r["exec_index"]): r for r in here.values()})
    if inputs_seen["stage31"] != inputs_seen["site"] or inputs_seen["stage31"]["check_ids"] != CHECK_IDS_SHA256:
        raise ExportError("inputs_sha256 differ between the experiments, or check_ids is not the repo's file")
    # the join (registration 3): run_id + selected_execution
    by_run = {r["run_id"]: r for r in rows}
    for result in results.values():
        row = by_run.get(result["run_id"])
        if row is None or row["task_id"] != result["task_id"] or row["experiment"] != result["experiment"]:
            raise ExportError(f"{result['file']}: not a counted WP6 run of its task and experiment")
    joined, null = [], []
    for row in rows:
        selected = row["selected_execution"]
        if selected is None:
            null.append(row["cell"])
            continue
        if (row["run_id"], selected["role"], selected["exec_index"]) not in results:
            raise ExportError(f"{row['cell']}: no eval_v4 result for its selected execution")
        joined.append(row["cell"])
    unscored_ids = {u["run_id"] for u in unscored}
    want_null = sorted([*wp6.NO_EVIDENCE, *wp6.BEFORE_HOOK])
    if len(joined) != FACTS["joined"] or sorted(null) != want_null \
            or unscored_ids != {by_run_cell["run_id"] for by_run_cell in rows if by_run_cell["cell"] in wp6.BEFORE_HOOK}:
        raise ExportError("the join is not D's 21 rows, or the null rows are not the 4 no-evidence + 2 MODEL_REFUSAL")
    # PM: the join adds up: 21 rows with a result + 4 no_evidence_launch + 2 MODEL_REFUSAL without an execution = 27
    no_evidence = sorted(c for c in null if c in wp6.NO_EVIDENCE)
    no_execution = sorted(r["cell"] for r in rows if r["cell"] in null and r["executions"] == 0
                          and r["result_code"] == "MODEL_REFUSAL" and r["run_id"] in unscored_ids)
    split = {"with_result": len(joined), "no_evidence_launch": len(no_evidence),
             "model_refusal_no_execution": len(no_execution)}
    if split != JOIN_SPLIT or sum(split.values()) != len(rows) or len(rows) != sum(JOIN_SPLIT.values()):
        raise ExportError(f"the join does not add up: {split} for {len(rows)} rows (expected {JOIN_SPLIT} = 27)")
    adapted_info = check_adapted(adapted, export_doc, rows)
    for row in rows:
        if row["cell"] in adapted_info["kinds"] and row["selected_execution"] is None and row["executions"] > 0:
            raise ExportError(f"{row['cell']}: indexed with an execution but no selected execution")
    doc = {
        "schema": SCHEMA,
        "eval_v4": dict(EVAL_V4),
        "pins": {"scored": {f"{SCORED_DEFAULT}/{k}": v for k, v in PINS.items()},
                 "adapted": {f"{ADAPTED_DEFAULT}/{ADAPTED_PIN[0]}": ADAPTED_PIN[1]},
                 "check_ids": {CHECK_IDS_FILE: CHECK_IDS_SHA256}, "inputs_sha256": inputs_seen["stage31"],
                 "scoring_contract": "absent"},
        "adapted": adapted_info,
        "runs": sorted(results.values(), key=lambda r: (r["run_id"], r["role"], r["exec_index"])),
        "unscored": unscored,
        "join": {"rule": "export row run_id + selected_execution -> <run_id>__<role>__<exec_index>.json",
                 "joined": len(joined), "null_selected_execution": sorted(null), "split": split,
                 "no_evidence_launch": no_evidence, "model_refusal_no_execution": no_execution},
        "counts": {e: {"results": sum(r["experiment"] == e for r in results.values()),
                       "overall": dict(sorted(Counter(r["overall"] for r in results.values()
                                                      if r["experiment"] == e).items()))} for e in EXPERIMENTS},
    }
    return wp6._dumps(doc)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=REPO_ROOT)
    parser.add_argument("--scored", type=Path, default=SCORED_DEFAULT)
    parser.add_argument("--adapted", type=Path, default=ADAPTED_DEFAULT)
    args = parser.parse_args(argv)
    try:
        data = build(args.scored, args.adapted, args.root)
    except (ExportError, wp6.ExportError, OSError, KeyError, TypeError, ValueError) as error:
        print(f"export_wp6_eval_v4: {error!r}", file=sys.stderr)
        return 1
    path = args.root / wp6.OUT_DIR / OUT_NAME
    path.write_bytes(data)
    add_entry(args.root / "data/MANIFEST.json", path, repo=REPO_SLUG,
              ref=f"Lane D eval_v4 {EVAL_V4['version']} ({EVAL_V4['tag']} {EVAL_V4['tag_object'][:8]} -> "
                  f"{EVAL_V4['commit'][:8]}) scoring of the WP6 rerun; converter {CONVERTER['commit'][:8]}",
              original_path=f"{args.scored} and {args.adapted}/{ADAPTED_PIN[0]}",
              extra={"eval_v4_version": EVAL_V4["version"], "eval_v4_source_sha256": EVAL_V4["source_sha256"],
                     "runs_sums_sha256": PINS[SUMS_NAME], "adapted_manifest_sha256": ADAPTED_PIN[1],
                     "converter_commit": CONVERTER["commit"], "converter_source_sha256": CONVERTER["source_sha256"],
                     "filter": "analysis/export_wp6_eval_v4.py field whitelist"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
