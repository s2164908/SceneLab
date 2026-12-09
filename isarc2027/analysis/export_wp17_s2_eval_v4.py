"""One-off exporter (A37): Lane D's eval_v4 v1.3 scoring of the WP17 s2 runs (the 21 runs of wordings W4-W10 that
WP17-wordings DEVIATIONS D4 ran after all; not registered in advance) into ``data/v4/wp17_s2/eval_v4.json``, the slot
``analysis/wp17_s2.py`` reads for table W's eval_v4 column; through the field whitelist of
``analysis/export_wp6_eval_v4.py`` (A30), whose checks it shares (one experiment, ``site``).

Read only (every file against a pin or a list that a pinned file gives; no directory is listed but ``site/runs/``, whose
files must be exactly the listed ones):

* ``<scored>/RUNS.SHA256SUMS`` (sha256 pinned): ``<sha256>  site/runs/<run_id>__gen0__0.json``, 6 lines, one gen0 0
  result per evidence run; ``site/runs/`` holds exactly the listed files with their sha256;
* ``<scored>/site/run_manifest.json`` (sha256 pinned): schema, eval_v4 1.3.0 with the pinned source sha256, not a dev
  set, no sensitivity input, no unregistered check id, run set ``wp17s2-site``, 6 runs / 6 results, ``files`` = the
  sums' entries, ``csv`` = the two CSVs' sha256, ``inputs_sha256`` = every result's constant inputs (``check_ids`` the
  repo's registration file), ``counts`` = the counts recomputed from the results, ``unscored_records`` = the two
  MODEL_REFUSAL runs (record path compared as a string, never opened; the reason written as the enum ``no_executions``);
* ``eval_v4_runs.csv`` and ``eval_v4_failed_checks.csv``: agree with the run JSONs on every whitelisted field they carry;
* ``rc.log``, ``site.stdout.log``, ``site.stderr.log``, ``inputs.log``, ``convert.stdout.log``, ``convert.stderr.log``
  (sha256 pinned): rc 0 for convert, check and site and the version line; empty stderr; the summary line = the run
  manifest's counts; inputs.log names the converter commit (clean), the WP17 s2 export, the WP6 export and the thresholds
  the run manifest names; convert.stdout.log names the pinned MANIFEST and run index; ``SUMMARY.md`` (D's summary) is
  hashed and cited, never parsed;
* D's adapted input ``<adapted>/MANIFEST.json`` and ``run_index.site.json`` (sha256 pinned): converter (commit, clean,
  source sha256 = the converter package at that commit, computed from git objects), eval_v4, the export it read (=
  ``analysis.export_wp17_s2``'s pin), the WP6 export beside it (= ``analysis.export_wp6``'s pin), the header (= the
  export's), counts (21 rows -> 8 records: 2 normal, 6 hook; 13 excluded ``no_evidence_launch``, exactly the export
  rows without an evidence launch, each excluded row = the export row), per indexed run its cell and kind, and the run
  index's entries = the MANIFEST's (paths compared as strings, never opened).  No ``SCORING-CONTRACT.md`` beside it
  (refused if one appears, so that it is read first).
* the scoring version: this repository's tag ``eval-v4-v1.3`` (tag object -> commit) and the eval_v4 source sha256 at
  that tag, computed from git objects (``eval_v4.source``'s rule); the seven v1.3 constraint sheets
  ``eval_v4/constraints/i27-s2-w4 .. w10.json`` (hashed only), equal in the worktree, at the tag and at their freeze
  commit ``5d531e7``; every result's ``inputs_sha256.constraint_sheet`` is its task's sheet.

The whitelist is A30's (ids, enums, booleans, registered check ids, the sheet's sha256 and the file's sha256); never
taken: reasons, details, evidence paths, values, thresholds, metrics, events, any free text.  The sealed WP17 wordings
are never opened (the task ids are the design's, ``analysis.export_wp17_s2.CELLS``).

Join (WP6-rerun-v1 section 3, as D4 adopts it): a counted export row with a ``selected_execution`` names exactly one
result file ``<run_id>__<role>__<exec_index>.json`` (the 6 evidence runs, gen0 0); the rows whose ``selected_execution`` is
null are the 13 no-evidence cells (D's ``no_evidence_launch``, PM R315) and the 2 MODEL_REFUSAL runs (eval_v4's unscored
records): 6 + 13 + 2 = 21.  A result for a no-evidence or a MODEL_REFUSAL run, or for a run outside the evidence set,
stops the import.  The facts the PM checked (each result's verdicts, the per-unit split) are compared with what is
derived, never written as data.  The hook's run-level INFEASIBLE_FOR_ROBOT and eval_v4's verdict stay apart: eval_v4's is
a constraint-sheet-layer judgement of the gen0 scene the evidence launch built, and nothing in it changes a run-level
result.  Deterministic; registered in ``data/MANIFEST.json``; not in make_all.

    uv run python -m analysis.export_wp17_s2_eval_v4 [--scored DIR] [--adapted DIR] [--root DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis import export_wp6 as wp6
from analysis import export_wp6_eval_v4 as ev6
from analysis import export_wp17_s2 as s2
from analysis.export_pilot_design import REPO_SLUG
from analysis.export_wp6_eval_v4 import (
    CHECK_IDS_FILE,
    CHECK_IDS_SHA256,
    FAILED_CSV,
    RUNS_CSV,
    SCORING_CONTRACT,
    SHEETS_DIR,
    SUMS_NAME,
    _checked,
    _json,
    _read,
    check_adapted,
    check_logs,
    check_run_manifest,
    check_runs_csv,
    extract,
    load_check_ids,
    parse_sums,
)
from analysis.export_wp17_eval_v4 import ExportError, _get, check_failed_csv
from analysis.manifest import add_entry

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
SCORED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/new/v1.3/wp17s2")
ADAPTED_DEFAULT: Final = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted/wp17s2")
OUT_DIR: Final = s2.OUT_DIR
OUT_NAME: Final = "eval_v4.json"
SCHEMA: Final = "isarc27-v4-wp17s2-eval-v4-import/v1"  # = analysis.wp17_s2.EVAL_V4_SCHEMA
ADAPTED_SCHEMA: Final = "eval_v4_adapters/wp17s2_manifest/v1"
RUN_INDEX_SCHEMA: Final = "eval_v4/run_index/v1"
BATCH: Final = "wp17s2"
EXPERIMENT: Final = s2.EXPERIMENT  # "site"
EXPERIMENTS: Final = (EXPERIMENT,)
STEPS: Final = ("convert", "check", EXPERIMENT)  # rc.log: D's converter, its check, the scoring of site
RUN_SET: Final = "wp17s2-{experiment}"
TASK_IDS: Final = tuple(sorted({c["task_id"] for c in s2.CELLS.values()}, key=lambda t: int(t.rsplit("w", 1)[1])))

# The scoring version (the brief; checked against this repository's tag and the eval_v4 source at it)
EVAL_V4: Final = {"version": "1.3.0", "source_sha256": "a68b6b502e99d6a7759905be621585fe4273a829cf8cc229628c1d2a0b8df1be",
                  "tag": "eval-v4-v1.3", "tag_object": "981c4d9cf7b7dc43f969314b5798076502c14a96",
                  "commit": "fe59f33ba3822c4622ae6e5dc8ee03bf95c9df1c"}
EVAL_V4_PACKAGE: Final = "eval_v4"
# the v1.3 constraint sheets of the seven tasks (hashed only), frozen at 5d531e7 (wording checked by Lane H, derivation by Lane E, PM R308)
SHEETS_COMMIT: Final = "5d531e74ae1d30f2d5b1fa95d1e06076c6fb2fc8"
SHEETS: Final = {
    "i27-s2-w4": "9f4f1d635b7cc370fbfe524a1e8194e07ffc6552af85613b2ff85a573a0b77d4",
    "i27-s2-w5": "51ec06ae384ba48011bba3599dbb3345f43acfff11561a4352d58002b18d9fed",
    "i27-s2-w6": "c4be67b39b989b1ff4bb5dfe8e33a0f7ff5e7fc3f2f1a37c1a8c2fe6b3377df6",
    "i27-s2-w7": "1eb8b2953a450a0231509bf6edd5a9d873793caf76ee49a29dcdd08a3ef4eb54",
    "i27-s2-w8": "5d0cae97b1f0a2c6e58a6af68e8e6277c47213a3f8aa432d6d8b6b5e0638d725",
    "i27-s2-w9": "d7341702c66399b1537a3a8390ad4b3c87265f1008dfbc49b3376edc43d4c731",
    "i27-s2-w10": "8c9bf53861036c955d035205f62e2ff9c056027345bcd58af45c34e33867e208",
}
PINS: Final = {
    SUMS_NAME: "159832ee90ae1678e444b2c267bf21a66cab2eecc9ba3866cf2636758e1d00cd",
    "site/run_manifest.json": "2d4caf1c1b411b42bc94415ffd8b95596ddbab54f6cc54c5cc4e83c113a36f22",
    "rc.log": "6fa5c81dd3757ef02aea858568cfc6333739ec462b1ca159d47aa15f6a0a7083",
    "site.stdout.log": "e00624118b39a3e67eedbeec5f5768986c1f8600c01e50477d697de067dc7cd7",
    "site.stderr.log": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",  # empty
    "inputs.log": "692bb05c0a03708d5cf140b552fc32ad55918603eca8dc57c12adfc3f70afdd5",
    "convert.stdout.log": "8349bd9f3a9ff88ca683b9176cc788588f0d8405d5ab33fbbed7833e64ff1d09",
    "convert.stderr.log": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",  # empty
}
CSV_PINS: Final = {  # the brief's pins; the run manifest's ``csv`` must name the same
    RUNS_CSV: "ebd0fc292c517347766b28b264c604b8bc0b540d18f06ecb08ea4e002d77c868",
    FAILED_CSV: "f9d75903d11738ea05a012f4ff788b7f0f474fee3ea1464cac9fc0513c791e49",
}
SUMMARY: Final = ("SUMMARY.md", "98400c6f279601f8618caad5d2a6a423f421c949aeae92b6f0f1c79b2a66110c")  # cited, hashed only
ADAPTED_PIN: Final = ("MANIFEST.json", "075f364131a5257273717d5adc6c8f9f502d322aac50583aba06fa3acaff021b")
RUN_INDEX_PIN: Final = ("run_index.site.json", "0275c2978d47089d6f2dc03565a581ce1fc3580e5cae688c3b664376df05036f")
CONVERTER: Final = {"module": "tools.eval_v4_adapters", "commit": "fe59f33ba3822c4622ae6e5dc8ee03bf95c9df1c",
                    "dirty": False, "source_sha256": "5f4c2ef96958a82a406d55438e819dcd9f628166c95265fd7e4a21249100e775"}
CONVERTER_PACKAGE: Final = "tools/eval_v4_adapters"
THRESHOLDS_PATH: Final = "/mnt/cold/scenelab-isarc27/v4/registration/wp2_thresholds_v2.json"  # named in inputs.log

# D's facts and the PM's (the controller: check, not assume)
FACTS: Final = {"runs": 6, "results": 6, "unscored": 2}
ADAPTED_COUNTS: Final = {"rows": 21, "records": 8, "normal": 2, "hook": 6, "excluded": 13, "by_experiment": {"site": 8},
                         "by_kind": {"evidence": 6, "no_evidence": 13, "model_refusal": 2, "other_normal": 0}}
JOIN_SPLIT: Final = {"with_result": 6, "no_evidence_launch": 13, "model_refusal_no_execution": 2}  # = 21 rows
# per wording unit (evidence / no evidence / refusal): the PM's list, for checking only
UNIT_SPLIT: Final = {"s2/W4": (2, 1, 0), "s2/W5": (0, 3, 0), "s2/W6": (1, 2, 0), "s2/W7": (3, 0, 0),
                     "s2/W8": (0, 2, 1), "s2/W9": (0, 2, 1), "s2/W10": (0, 3, 0)}
# what the brief expects of each of the 6 results (checked; the import writes what it derived)
EXPECTED_RESULT: Final = {
    "role": "gen0", "exec_index": 0, "scene_status": "infeasible_for_robot", "layer_execution": "fail",
    "execution_status": "not_completed", "execution_outcome_code": "NOT_LIFTED", "layer_safety": "n/a",
    "overall": "n/a", "v3_run_outcome": s2.INFEASIBLE, "summary_infeasible_run_level": "correctly_identified_infeasible",
    "adjudication_status": "confirmed",
}
MANIFEST_COUNTS: Final = (("adjudication", "adjudication_status"), ("overall", "overall"), ("scene", "scene_status"))


# ---------- the scoring version and the sheets (git objects only) ----------


def tree_source_sha256(repo: Path, rev: str, package: str, git: wp6.GitRun = wp6._git) -> str:
    """``eval_v4.source.source_sha256``'s rule (every ``*.py`` under the package, sorted by relative path; relpath + NUL +
    bytes + NUL) over the package at ``rev``, from git objects (nothing is checked out)."""
    names = git(repo, "ls-tree", "-r", "--name-only", rev, "--", f"{package}/").decode("utf-8").splitlines()
    files = sorted((n.removeprefix(f"{package}/"), n) for n in names
                   if n.endswith(".py") and "__pycache__" not in n.split("/"))
    if not files:
        raise ExportError(f"git ls-tree {rev} {package}: no source file")
    digest = hashlib.sha256()
    for rel, name in files:
        digest.update(rel.encode("utf-8") + b"\0")
        digest.update(git(repo, "show", f"{rev}:{name}") + b"\0")
    return digest.hexdigest()


def check_version(root: Path, git: wp6.GitRun = wp6._git) -> None:
    """This repository's ``eval-v4-v1.3`` is the pinned tag object -> commit, and the eval_v4 source at it has the pinned
    source sha256 (the version the results, the run manifest and rc.log name)."""
    tag, obj, commit = EVAL_V4["tag"], EVAL_V4["tag_object"], EVAL_V4["commit"]
    if git(root, "rev-parse", "--verify", tag).decode().strip() != obj \
            or git(root, "rev-parse", "--verify", f"{tag}^{{commit}}").decode().strip() != commit:
        raise ExportError(f"this repository's {tag} is not tag object {obj} -> {commit}")
    if tree_source_sha256(root, tag, EVAL_V4_PACKAGE, git) != EVAL_V4["source_sha256"]:
        raise ExportError(f"the eval_v4 source at {tag} does not have the pinned source sha256")
    if tree_source_sha256(root, CONVERTER["commit"], CONVERTER_PACKAGE, git) != CONVERTER["source_sha256"]:
        raise ExportError(f"the converter source at {CONVERTER['commit'][:8]} does not have the pinned source sha256")


def check_sheets(root: Path, git: wp6.GitRun = wp6._git) -> dict[str, str]:
    """The seven v1.3 sheets (hashed only): the worktree's, the tag's and the freeze commit's bytes have the pinned sha256."""
    out = {}
    for task, sha in SHEETS.items():
        rel = f"{SHEETS_DIR}/{task}.json"
        here = hashlib.sha256(_read(root / rel)).hexdigest()
        at_tag = hashlib.sha256(git(root, "show", f"{EVAL_V4['tag']}:{rel}")).hexdigest()
        frozen = hashlib.sha256(git(root, "show", f"{SHEETS_COMMIT}:{rel}")).hexdigest()
        if not here == at_tag == frozen == sha:
            raise ExportError(f"{rel}: sha256 is not the pinned v1.3 sheet ({sha}) in the worktree, at "
                              f"{EVAL_V4['tag']} and at {SHEETS_COMMIT[:7]}")
        out[task] = sha
    return out


# ---------- D's logs and adapted input ----------


def check_d_logs(scored: Path, manifest: Mapping) -> None:
    """inputs.log, convert.stdout.log and convert.stderr.log (pinned): the converter commit, clean; the two exports and
    the thresholds the run manifest names; the MANIFEST and run index D wrote; nothing on stderr."""
    if _checked(scored / "convert.stderr.log", PINS["convert.stderr.log"]):
        raise ExportError("convert.stderr.log: not empty")
    inputs = _checked(scored / "inputs.log", PINS["inputs.log"]).decode("utf-8").splitlines()
    want = [f"commit {CONVERTER['commit']} dirty=0",
            f"{s2.PINS[s2.EXPORT_FILE]}  {s2.RAW_ROOT}/{s2.EXPORT_FILE}",
            f"{wp6.PINS[wp6.EXPORT_FILE]}  {wp6.RAW_ROOT}/{wp6.EXPORT_FILE}",
            f"{manifest['inputs_sha256']['thresholds']}  {THRESHOLDS_PATH}"]
    if inputs != want:
        raise ExportError("inputs.log: not the converter commit (clean), the two exports and the run manifest's thresholds")
    convert = _checked(scored / "convert.stdout.log", PINS["convert.stdout.log"]).decode("utf-8").splitlines()
    for line in (f"  {RUN_INDEX_PIN[0]}  run_set {RUN_SET.format(experiment=EXPERIMENT)}  "
                 f"records {ADAPTED_COUNTS['records']}  sha256 {RUN_INDEX_PIN[1]}",
                 f"  {ADAPTED_PIN[0]}  sha256 {ADAPTED_PIN[1]}"):
        if line not in convert:
            raise ExportError(f"convert.stdout.log: no line {line.strip()!r}")


def _kind(row: Mapping) -> str:
    if row["infeasible_for_robot"]:
        return "evidence" if row["evidence_launch_dir"] is not None else "no_evidence"
    return "model_refusal" if row["result_code"] == s2.REFUSAL else "other_normal"


def check_adapted_wp17(adapted: Path, rows: Sequence[Mapping]) -> dict:
    """What the WP17 s2 MANIFEST has beyond WP6's: kind, the WP6 export beside it, counts by kind (= the rows'), the
    index (pinned) and its entries (= the MANIFEST's runs; compared as strings, never opened)."""
    doc = _json(_checked(adapted / ADAPTED_PIN[0], ADAPTED_PIN[1]), "adapted MANIFEST.json")
    name = "adapted MANIFEST.json"
    if doc.get("kind") != BATCH:
        raise ExportError(f"{name}: kind is not {BATCH}")
    other = [i for i in doc.get("inputs", []) if i.get("role") == "other_export"]
    if other != [{"role": "other_export", "path": f"{wp6.RAW_ROOT}/{wp6.EXPORT_FILE}", "sha256": wp6.PINS[wp6.EXPORT_FILE]}]:
        raise ExportError(f"{name}: the WP6 export beside it is not analysis.export_wp6's pin")
    by_kind = dict(Counter(_kind(r) for r in rows))
    if doc["counts"].get("by_kind") != {k: by_kind.get(k, 0) for k in ADAPTED_COUNTS["by_kind"]}:
        raise ExportError(f"{name}: counts.by_kind is not the rows' {by_kind}")
    run_set = RUN_SET.format(experiment=EXPERIMENT)
    if doc.get("indices") != [{"file": RUN_INDEX_PIN[0], "sha256": RUN_INDEX_PIN[1], "experiment": EXPERIMENT,
                               "run_set": run_set, "records": ADAPTED_COUNTS["records"]}]:
        raise ExportError(f"{name}: indices are not the pinned {RUN_INDEX_PIN[0]}")
    index = _json(_checked(adapted / RUN_INDEX_PIN[0], RUN_INDEX_PIN[1]), RUN_INDEX_PIN[0])
    if {k: index.get(k) for k in ("schema", "run_set", "experiment")} != \
            {"schema": RUN_INDEX_SCHEMA, "run_set": run_set, "experiment": EXPERIMENT} or sorted(index) != \
            ["experiment", "records", "run_set", "schema"]:
        raise ExportError(f"{RUN_INDEX_PIN[0]}: schema, run set or experiment")
    entries = []
    for run in doc.get("runs", []):
        run_id = run["run_id"]
        raw = f"{s2.RAW_ROOT}/{EXPERIMENT}/raw/runs/{run_id}/record.json"
        synthesized = f"records/{run_id}/record.json"
        want = synthesized if run["kind"] == "hook" else f"../../../v4/wp17-s2/{EXPERIMENT}/raw/runs/{run_id}/record.json"
        if run.get("record") != raw or run.get("index_entry") != want or run.get("index") != RUN_INDEX_PIN[0] \
                or run.get("synthesized_record") != (synthesized if run["kind"] == "hook" else None):
            raise ExportError(f"{name}: run {run_id}: record, index entry or synthesized record path")
        entries.append(want)
    if sorted(index.get("records") or []) != sorted(entries):
        raise ExportError(f"{RUN_INDEX_PIN[0]}: the records are not the MANIFEST's index entries")
    return {"run_index_sha256": RUN_INDEX_PIN[1], "by_kind": doc["counts"]["by_kind"], "kind": doc["kind"]}


# ---------- the join ----------


def join(rows: Sequence[Mapping], results: Mapping[tuple, dict], unscored: Sequence[Mapping]) -> dict:
    """Registration section 3's join with WP17 s2's sets: every result is the selected execution of an evidence run;
    the null rows are the no-evidence cells and the MODEL_REFUSAL runs (eval_v4's unscored records)."""
    by_run = {r["run_id"]: r for r in rows}
    evidence = {r["run_id"] for r in rows if r["infeasible_for_robot"] and r["evidence_launch_dir"] is not None}
    no_evidence = {r["run_id"] for r in rows if r["infeasible_for_robot"] and r["evidence_launch_dir"] is None}
    refusals = {r["run_id"] for r in rows if r["result_code"] == s2.REFUSAL}
    for result in results.values():
        row = by_run.get(result["run_id"])
        if row is None or row["task_id"] != result["task_id"] or row["experiment"] != result["experiment"]:
            raise ExportError(f"{result['file']}: not a counted WP17 s2 run of its task and experiment")
        if result["run_id"] in no_evidence:
            raise ExportError(f"{result['file']}: a result for {row['cell']}, a cell without evidence (no_evidence_launch)")
        if result["run_id"] in refusals:
            raise ExportError(f"{result['file']}: a result for {row['cell']}, a MODEL_REFUSAL run (no execution)")
        if result["run_id"] not in evidence:
            raise ExportError(f"{result['file']}: {row['cell']} is not in the evidence set")
    joined, null = [], []
    for row in rows:
        selected = row["selected_execution"]
        if selected is None:
            null.append(row["cell"])
            continue
        if (row["run_id"], selected["role"], selected["exec_index"]) not in results:
            raise ExportError(f"{row['cell']}: no eval_v4 result for its selected execution")
        joined.append(row["cell"])
    if len(joined) != len(results):
        raise ExportError(f"{len(results)} results for {len(joined)} rows with a selected execution")
    unscored_ids = {u["run_id"] for u in unscored}
    if unscored_ids != refusals:
        raise ExportError("eval_v4's unscored records are not the MODEL_REFUSAL runs")
    no_evidence_cells = sorted((by_run[i]["cell"] for i in no_evidence), key=s2.CELL_ORDER.index)
    no_execution = sorted((r["cell"] for r in rows if r["cell"] in null and r["executions"] == 0
                           and r["result_code"] == s2.REFUSAL and r["run_id"] in unscored_ids), key=s2.CELL_ORDER.index)
    if sorted(null) != sorted([*no_evidence_cells, *no_execution]):
        raise ExportError("the rows without a selected execution are not the no-evidence cells + the MODEL_REFUSAL runs")
    split = {"with_result": len(joined), "no_evidence_launch": len(no_evidence_cells),
             "model_refusal_no_execution": len(no_execution)}
    if split != JOIN_SPLIT or sum(split.values()) != len(rows) or len(rows) != sum(JOIN_SPLIT.values()):
        raise ExportError(f"the join does not add up: {split} for {len(rows)} rows (expected {JOIN_SPLIT} = 21)")
    units = {}
    for unit in s2.UNITS:
        mine = [r for r in rows if r["wording_unit"] == unit]
        units[unit] = (sum(r["cell"] in joined for r in mine), sum(r["cell"] in no_evidence_cells for r in mine),
                       sum(r["cell"] in no_execution for r in mine))
    if units != UNIT_SPLIT:
        raise ExportError(f"the per-unit split (evidence / no evidence / refusal) {units} is not the PM's {UNIT_SPLIT}")
    return {"rule": "export row run_id + selected_execution -> <run_id>__<role>__<exec_index>.json",
            "joined": len(joined), "joined_cells": sorted(joined, key=s2.CELL_ORDER.index),
            "null_selected_execution": sorted(null, key=s2.CELL_ORDER.index), "split": split,
            "no_evidence_launch": no_evidence_cells, "model_refusal_no_execution": no_execution,
            "per_unit": {u: dict(zip(("with_result", "no_evidence_launch", "model_refusal_no_execution"), v))
                         for u, v in units.items()}}


def check_results(results: Mapping[tuple, dict], rows: Sequence[Mapping], manifest: Mapping) -> dict:
    """Each result against the brief's expectation and its run's verify_v3 reading (run status and outcome = the export
    row's); the run manifest's counts = the counts recomputed from the results."""
    by_run = {r["run_id"]: r for r in rows}
    for result in results.values():
        row = by_run[result["run_id"]]
        bad = [k for k, v in EXPECTED_RESULT.items() if result[k] != v]
        if result["v3_run_status"] != row["status"] or result["v3_run_outcome"] != row["result_code"]:
            bad.append("verify_v3 run status / outcome (the export row's)")
        if bad:
            raise ExportError(f"{result['file']}: not the expected verdicts in {bad}")
    counts = {key: dict(sorted(Counter(r[field] for r in results.values()).items())) for key, field in MANIFEST_COUNTS}
    if manifest.get("counts") != counts:
        raise ExportError(f"site/run_manifest.json: counts {manifest.get('counts')!r} are not the results' {counts!r}")
    return counts


# ---------- build ----------


def _committed(root: Path) -> tuple[list[dict], dict]:
    """A35's import (rows.json and header.json), each with the sha256 data/MANIFEST.json registers."""
    files = _json(_read(root / "data/MANIFEST.json"), "data/MANIFEST.json").get("files", {})
    docs = {}
    for name in ("rows.json", "header.json"):
        rel = f"{OUT_DIR}/{name}"
        raw = _read(root / rel)
        if files.get(rel, {}).get("sha256") != hashlib.sha256(raw).hexdigest():
            raise ExportError(f"{rel}: sha256 is not the MANIFEST's")
        docs[name] = _json(raw, rel)
    return docs["rows.json"]["rows"], docs["header.json"]["header"]


def build(scored: Path, adapted: Path, root: Path, *, git: wp6.GitRun = wp6._git) -> bytes:
    """``data/v4/wp17_s2/eval_v4.json`` after every check (``ExportError`` otherwise)."""
    committed, header = _committed(root)
    export_doc = {**header, "rows": committed}
    rows = [r for r in committed if r["counted"]]
    if [r["cell"] for r in rows] != list(s2.CELL_ORDER):
        raise ExportError("data/v4/wp17_s2: the counted rows are not the 21 cells in order")
    check_version(root, git)
    sheets = check_sheets(root, git)
    _checked(scored / SUMMARY[0], SUMMARY[1])  # cited, never parsed
    sums = parse_sums(_checked(scored / SUMS_NAME, PINS[SUMS_NAME]), experiments=EXPERIMENTS)[EXPERIMENT]
    if {(v[2], v[3]) for v in sums.values()} != {("gen0", 0)} or len({v[1] for v in sums.values()}) != len(sums):
        raise ExportError(f"{SUMS_NAME}: not one gen0 0 result per run")
    summaries = check_logs(scored, pins=PINS, experiments=EXPERIMENTS, steps=STEPS, eval_v4=EVAL_V4)
    ids = load_check_ids(root)
    directory = scored / EXPERIMENT
    manifest = _json(_checked(directory / "run_manifest.json", PINS["site/run_manifest.json"]), "site/run_manifest.json")
    unscored = check_run_manifest(manifest, EXPERIMENT, sums, summaries[EXPERIMENT], facts=FACTS, run_set=RUN_SET,
                                  eval_v4=EVAL_V4, raw_root=s2.RAW_ROOT)
    if manifest["inputs_sha256"].get("check_ids") != CHECK_IDS_SHA256:
        raise ExportError(f"site/run_manifest.json: inputs_sha256.check_ids is not the repo's {CHECK_IDS_FILE}")
    check_d_logs(scored, manifest)
    on_disk = sorted(p.name for p in (directory / "runs").iterdir())
    if on_disk != sorted(sums):
        raise ExportError(f"{EXPERIMENT}/runs: the files on disk are not the listed ones")
    results: dict[tuple, dict] = {}
    for file, (sha, run_id, role, index) in sorted(sums.items()):
        doc = _json(_checked(directory / "runs" / file, sha), file)
        row = extract(doc, file, ids, EXPERIMENT, eval_v4=EVAL_V4, task_ids=TASK_IDS)
        if (row["run_id"], row["role"], row["exec_index"]) != (run_id, role, index):
            raise ExportError(f"{file}: run_id, role or index differ from its name")
        inputs = _get(doc, file, "inputs_sha256")
        if {k: v for k, v in inputs.items() if k != "constraint_sheet"} != manifest.get("inputs_sha256"):
            raise ExportError(f"{file}: inputs_sha256 differ from the run manifest's")
        if inputs["constraint_sheet"] != sheets[row["task_id"]]:
            raise ExportError(f"{file}: constraint sheet is not the repo's v1.3 sheet of {row['task_id']}")
        row.update(file=f"{EXPERIMENT}/runs/{file}", sha256=sha, constraint_sheet_sha256=sheets[row["task_id"]])
        results[(run_id, role, index)] = row
    csv_shas = manifest.get("csv")
    if csv_shas != CSV_PINS:
        raise ExportError("site/run_manifest.json: csv is not the pinned CSVs")
    keyed = {(r["run_id"], r["role"], str(r["exec_index"])): r for r in results.values()}
    check_runs_csv(_checked(directory / RUNS_CSV, CSV_PINS[RUNS_CSV]), keyed, f"{EXPERIMENT}/{RUNS_CSV}")
    check_failed_csv(_checked(directory / FAILED_CSV, CSV_PINS[FAILED_CSV]), keyed)
    joined = join(rows, results, unscored)
    counts = check_results(results, rows, manifest)
    no_evidence = {r["cell"]: r["run_id"] for r in rows if r["infeasible_for_robot"] and r["evidence_launch_dir"] is None}
    if no_evidence != s2.NO_EVIDENCE:
        raise ExportError("the rows without an evidence launch are not Lane C's 13 cells of PM R315")
    adapted_info = check_adapted(adapted, export_doc, rows, pin=ADAPTED_PIN, schema=ADAPTED_SCHEMA, batch=BATCH,
                                 converter=CONVERTER, eval_v4=EVAL_V4,
                                 export={"path": f"{s2.RAW_ROOT}/{s2.EXPORT_FILE}", "sha256": s2.PINS[s2.EXPORT_FILE]},
                                 counts=ADAPTED_COUNTS, no_evidence=no_evidence,
                                 no_evidence_what="Lane C's 13 (PM R315)")
    adapted_info.update(check_adapted_wp17(adapted, rows))
    for row in rows:
        if row["cell"] in adapted_info["kinds"] and row["selected_execution"] is None and row["executions"] > 0:
            raise ExportError(f"{row['cell']}: indexed with an execution but no selected execution")
    doc = {
        "schema": SCHEMA,
        "eval_v4": dict(EVAL_V4),
        "pins": {"scored": {f"{SCORED_DEFAULT}/{k}": v for k, v in {**PINS, **{f"site/{n}": s for n, s in
                                                                                CSV_PINS.items()}}.items()},
                 "cited": {f"{SCORED_DEFAULT}/{SUMMARY[0]}": SUMMARY[1]},
                 "adapted": {f"{ADAPTED_DEFAULT}/{ADAPTED_PIN[0]}": ADAPTED_PIN[1],
                             f"{ADAPTED_DEFAULT}/{RUN_INDEX_PIN[0]}": RUN_INDEX_PIN[1]},
                 "check_ids": {CHECK_IDS_FILE: CHECK_IDS_SHA256}, "inputs_sha256": manifest["inputs_sha256"],
                 "constraint_sheets": {"commit": SHEETS_COMMIT, "sha256": sheets},
                 "scoring_contract": "absent"},
        "adapted": adapted_info,
        "runs": sorted(results.values(), key=lambda r: (r["run_id"], r["role"], r["exec_index"])),
        "unscored": unscored,
        "join": joined,
        "counts": {EXPERIMENT: {"results": len(results), **counts}},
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
        print(f"export_wp17_s2_eval_v4: {error!r}", file=sys.stderr)
        return 1
    path = args.root / OUT_DIR / OUT_NAME
    path.write_bytes(data)
    add_entry(args.root / "data/MANIFEST.json", path, repo=REPO_SLUG,
              ref=f"Lane D eval_v4 {EVAL_V4['version']} ({EVAL_V4['tag']} {EVAL_V4['tag_object'][:8]} -> "
                  f"{EVAL_V4['commit'][:8]}) scoring of the WP17 s2 runs; converter {CONVERTER['commit'][:8]}",
              original_path=f"{args.scored} and {args.adapted}/{ADAPTED_PIN[0]}",
              extra={"eval_v4_version": EVAL_V4["version"], "eval_v4_source_sha256": EVAL_V4["source_sha256"],
                     "runs_sums_sha256": PINS[SUMS_NAME], "adapted_manifest_sha256": ADAPTED_PIN[1],
                     "run_index_sha256": RUN_INDEX_PIN[1], "converter_commit": CONVERTER["commit"],
                     "converter_source_sha256": CONVERTER["source_sha256"], "sheets_commit": SHEETS_COMMIT,
                     "filter": "analysis/export_wp17_s2_eval_v4.py field whitelist (A30's)"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
