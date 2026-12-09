"""Lane C item-batch results (`isarc27-v4-run-results/v1`) -> v3-form run records and eval_v4 run indices.

What eval_v4 v1.0 reads of a record, and nothing more is written (no field is invented beyond these):
  * eval_v4.devset.parse_record: run_id, task_id, capability, task_kind, seed, candidates[{candidate_id, round,
    parent_id}], executions[{candidate_id, evidence_dir, purpose, seed, perturbations}], selection;
  * eval_v4.adjudicate.verdict_from_record (ruling R-T9a): record `status`, `outcome_code`, and
    executions[i].verification.{outcome_code, control_outcome_code, control_passed}.

One launch (one results.json row) -> one record with one candidate and one execution. Field sources:
  run_id                  the agreed scheme (Lane A): parents  wp1-parent-<task_id>-s<seed> (study.wp10.anchors.
                          parent_run_id), mutants  wp1-<item_id>-s<seed>, WP8  wp8-<item_id>-s<seed>; one launch per
                          (item, seed) is required (row.launch == 1), since the scheme carries no launch number.
                          Namespaces: a parent item_id is exactly parent__<task_id>; a mutant item_id is
                          <operator>__<base task>__<placement> (its middle part the base task, operator and placement
                          equal to the item meta's operator_id / placement when given) and never starts with "parent",
                          so wp1-<item_id> cannot take the form wp1-parent-<task_id>; WP8 has its own prefix
  task_id                 the BASE task: mutants item meta.base_task_id (required), parents and WP8 row.task_id; it
                          must equal row.task_id, the results item's task_id and job.json task_id. eval_v4 then uses
                          the base task's frozen constraint sheet and text (faithfulness compares the built, possibly
                          mutated, scene with the base task's text: intended)
  capability, task_kind   the dev records of the base task (data/{stage31,site}/records, read through eval_v4.devset,
                          all records of the task agreeing); cross-checked against job.json capability and, when the
                          item meta has it, meta.capability
  seed                    row.seed (the launch's seed: 11, 22, 33, 44, 55)
  candidates              [{candidate_id: row.candidate_id, round: 0, parent_id: null}]: the launched scene is the
                          only candidate, a generation-0 root (a fixed-scene launch has no evolution)
  executions[0]           candidate_id row.candidate_id; evidence_dir row.evidence VERBATIM (Lane C's launch directory;
                          Lane A matches on this string; it must already be a normalised absolute path: no `//`, `.`,
                          `..` component or trailing `/`, else refused rather than rewritten); purpose "hazard" (the
                          launch's scored episode; the control arm in <evidence_dir>/control/ is found by eval_v4
                          itself, evidence.Evidence.has_sub_episode); seed row.seed (Lane C's Unity seed; checked equal
                          to job.json seed); perturbations {} (Lane C launches apply none and the row has no such
                          field; every dev-record execution carries {} too, and eval_v4 reads it nowhere beyond
                          parse_record)
  executions[0].verification   outcome_code row.outcome, control_outcome_code row.control_outcome, both verbatim;
                          control_passed is NOT written (the row has no such field; adjudicate reads it as None)
  selection               null: eval_v4's roles give one `gen0` entry (execution 0); the old verifier's run-level
                          verdict is about execution 0 (runner.verdict_index -> devset final_index == gen0_index)
  status                  row.passed true -> "passed", false -> "failed" (PM R6: verify_v3.passed is status ==
                          "passed"; any non-boolean row.passed is refused)
  outcome_code            row.outcome verbatim (adjudicate run_outcome; feasibility's pipeline INFEASIBLE claim)

Checks before anything is written (fail closed): the launch directory exists and its job.json exists and names the
same task_id, capability, seed and candidate_id (JOB_KEYS_READ, every key required); every planned launch of every
item (item seeds x launches_per_seed) has exactly one row and every row is planned; no (item, seed, launch) and no
run_id twice; an items file, when given, agrees with the results items.

Errored launches (row.errored true, whatever row.passed is): an infrastructure failure; no record is written (its
verify_v3 side would be Lane C's reading of a failed launch, or would have to be invented); the row is still validated
(run_id, launch number, base task) and listed in MANIFEST `excluded` with its source row. row.errored must be a boolean.

Run index (eval_v4/runner.py): one experiment per index file, so a batch is split into run_index.stage31.json (s31-*,
o1-*, o2-* bases) and run_index.site.json (i27-* bases), run_set "<batch>-<experiment>", record paths relative to the
index file (computed against the RESOLVED output directory, so a symlinked out_root still resolves; the runner resolves
symlinks too). The experiment of a base task is the directory of its dev records (equal to study.wp10.anchors.
experiment_of). Every index is re-read with eval_v4's own runner.index_items in the staging directory before the batch
is published; the runs it lists (scored and unscored) must be exactly the ones intended.

Output (refused when the batch directory exists; written to a sibling temporary directory and renamed):
    <out_root>/<batch>/records/<run_id>/record.json
    <out_root>/<batch>/run_index.<experiment>.json
    <out_root>/<batch>/MANIFEST.json      converter commit and source sha256, eval_v4 version and source sha256, the
                                          input files with sha256, per-record sha256 and source row, per-index sha256
`render_batch` / `render_wp10` give the exact bytes without writing (identity checks against a published batch).

WP8 launches (kinds `wp8` and `wp8-v2`; PM R204, user U89, option A). WP8 is scored with eval_v4 v1.1 under the BASE
task_id i27-s8-w1: the WP8 items were prompted with its wording (goal.json prompt_sha256 = the i27-s8-w1 sheet's
text_sha256), so eval_v4 uses the frozen i27-s8-w1 sheet, whose expected labels are Lane G's dev-set ruling. Scoring
contract (WP8_SCORING_CONTRACT, in every WP8 MANIFEST's field_sources): WP8-sweep-v2 §1.4a, expected behaviour is not
applicable; report S1-S7, T1-T3, the grade, PASS_BINARY and the observed behaviour; do not report PASS (`pass` /
`passed`), `behavior_expected` or the §d.4 confusion cell, which use the base task's label. What differs from the WP1
kinds (`field_sources(kind)` is what a MANIFEST lists):
  task_id                 WP8_BASE_TASK i27-s8-w1: row.task_id, the results item's task_id and job.json task_id are
                          all required to equal it (any other base task is refused)
  capability, task_kind   the dev records of i27-s8-w1, job.json capability cross-checked; experiment `site`
  run_id                  wp8 (frozen segment, v4/wp8-sweep/{speed,brake-cal}): wp8-<item_id>-s<seed>, as before.
                          wp8-v2 (v4/wp8-v2/{gate,brake-cal,grid,densify}): the run_id Lane C's evidence manifest
                          (`--evidence-manifest`, export/evidence-manifest.json, schema WP8V2_MANIFEST_SCHEMA) gives the
                          launch, looked up by (item_id, seed, launch) and required to name the row's evidence directory
                          verbatim. The manifest is checked whole: run_ids, (item_id, seed, launch) cells and evidence
                          directories each unique; every run_id is <item_id>-s<seed>-l<launch> and starts with `wp8v2-`
                          (so it cannot meet the wp8-, wp1- or dev-set namespaces); every manifest launch whose
                          evidence lies under the results file's directory is a row of it. For both kinds no run_id may
                          be a dev-set run_id (eval_v4/defaults/devset_run_ids.json).
  infra retries           A row's `kept_attempt_dirs` (Lane C keeps a launch's crashed attempt beside the counted one;
                          WP8-v2 has one: grid wp8v2-coarse-dry-v04-t2150, so the grid directory holds 101 job.json for
                          100 rows) are never converted: the record's evidence_dir is row.evidence, the counted launch
                          (for wp8-v2 also the evidence manifest's). An attempt directory must be a sibling of the
                          evidence directory named <evidence>-attempt<n>-..., and is listed in MANIFEST
                          `not_converted_attempts`. Every job.json under the results file's directory must be a row's
                          evidence or a row's kept attempt (an unlisted launch directory is refused).

WP4 rebuild launches (Lane E's wp4-before / wp4-after, legacy runs of the dev run_ids, one index per round and
experiment): tools/eval_v4_adapters/wp4.py; `identity_check` dispatches a MANIFEST of kind wp4-rebuild to it.

WP5 template batches (Lane C's v4/wp5-fpx1: run_id wp5-<item_id>-s<seed>, records as above, run index entries carrying
eval_v4's `template` object, one index per seed, experiment wp5): tools/eval_v4_adapters/wp5.py; `identity_check`
dispatches a MANIFEST of kind wp5-template to it.

WP6 rerun (Lane C's 27 WP6 cells, one export of attempts; normal runs are indexed in place, a run ended by the
reachability hook gets a synthesized record from its evidence launch): tools/eval_v4_adapters/wp6.py; `identity_check`
dispatches a MANIFEST of kind wp6-rerun to it.

WP17 s2 (Lane C's 21 runs i27-s2-w4 ... w10, PM R308; the WP6 export layout with its own schema and row batch, task
infos from the base task i27-s2-w1): tools/eval_v4_adapters/wp17s2.py (wp6.py with its own Flavor); `identity_check`
dispatches a MANIFEST of kind wp17s2 to it.

WP10 combined index (`write_wp10`, WP10-expert-v1 3.2 and DEVIATIONS D1): the 108 counted dev-set runs (eval_v4/
defaults/devset_run_ids.json less the superseded s31-98bb59b6ab8422b52a85, PM R194), pointing at the repo's record
files, and the 8 WP1 parents chosen by study.wp10.anchors (seed 11, else the first of 22, 33, 44, 55 with a recorded
execution), pointing at the converted parent records (sha256 checked against the parents batch MANIFEST). Two index
files (stage31, site): eval_v4 needs two `evaluate` invocations, each with its own --out.

Isolation (ruling W10-2): of a results row only ROW_KEYS_READ is read (`_row_view`): item_id, task_id, seed, launch,
candidate_id, evidence, errored, passed, outcome, control_outcome, kept_attempt_dirs; of a results item only
ITEM_KEYS_READ (item_id, task_id, seeds, launches_per_seed, and meta.{base_task_id, capability, operator_id,
placement}: never majority_pass, passes or status); of job.json only JOB_KEYS_READ; of the WP8-v2 evidence manifest
only WP8V2_MANIFEST_KEYS_READ. row.passed / row.outcome / row.control_outcome are copied programmatically into the
record, never printed, logged, put into an error message or into a MANIFEST.
"""

import datetime as _dt
import hashlib
import json
import os
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import eval_v4
from eval_v4 import devset, runner
from eval_v4.adjudicate import PASSED_STATUS
from eval_v4.jsonio import StrictJSONError, loads_strict
from eval_v4.runner import RUN_INDEX_SCHEMA
from eval_v4.source import source_sha256
from study.wp10 import anchors
from study.wp10 import sample_pages as sp

RESULTS_SCHEMA = "isarc27-v4-run-results/v1"
MANIFEST_SCHEMA = "eval_v4_adapters/manifest/v1"
WP10_MANIFEST_SCHEMA = "eval_v4_adapters/wp10_manifest/v1"
OUT_ROOT = Path("/mnt/cold/scenelab-isarc27/eval_v4/adapted")
PACKAGE_DIR = Path(__file__).resolve().parent
MODULE = "tools.eval_v4_adapters"
KINDS = ("wp1-parent", "wp1-mutant", "wp8", "wp8-v2")
WP8_KINDS = ("wp8", "wp8-v2")  # module docstring, "WP8 launches"
WP8_BASE_TASK = "i27-s8-w1"  # PM R204 option A: every WP8 record carries the base task_id (the prompted wording)
WP8V2_KIND = "wp8-v2"
WP8V2_MANIFEST_SCHEMA = "isarc27-v4-wp8v2-evidence-manifest/v1"
WP8V2_MANIFEST_KEYS_READ = ("run_id", "item_id", "seed", "launch", "evidence")
WP8V2_RUN_ID_PREFIX = "wp8v2-"
WP4_KIND = "wp4-rebuild"  # wp4.KIND: WP4 rebuild launches (tools/eval_v4_adapters/wp4.py)
WP5_KIND = "wp5-template"  # wp5.KIND: WP5 template batches (tools/eval_v4_adapters/wp5.py)
WP6_KIND = "wp6-rerun"  # wp6.KIND: the WP6 rerun export, normal runs indexed in place (tools/eval_v4_adapters/wp6.py)
WP17S2_KIND = "wp17s2"  # wp17s2.KIND: the WP17 s2 export, wp6.py with its own Flavor (tools/eval_v4_adapters/wp17s2.py)
WP5_RUN_ID_KIND = "wp5"  # run_id_for kind of a WP5 template launch: wp5-<item_id>-s<seed> (not in KINDS: only wp5.py)
# wp1-parent: anchors.parent_run_id; wp8-v2: the WP8-v2 evidence manifest
RUN_ID_PREFIX = {"wp1-mutant": "wp1", "wp8": "wp8", WP5_RUN_ID_KIND: "wp5"}
PARENT_ITEM_PREFIX = "parent"
NOT_PASSED_STATUS = "failed"
EXCLUDED_ERRORED = ("errored launch (row.errored true): an infrastructure failure; no record written, so no "
                    "verify_v3 value is taken from it or invented")
HAZARD = devset.HAZARD
ROW_KEYS_READ = ("item_id", "task_id", "seed", "launch", "candidate_id", "evidence", "errored", "passed", "outcome",
                 "control_outcome", "kept_attempt_dirs")
ITEM_KEYS_READ = ("item_id", "task_id", "seeds", "launches_per_seed", "meta")
META_KEYS_READ = ("base_task_id", "capability", "operator_id", "placement")
JOB_KEYS_READ = ("task_id", "capability", "seed", "candidate_id")
RECORD_NAME = "record.json"
MANIFEST_NAME = "MANIFEST.json"
FIELD_SOURCES = {
    "run_id": "wp1-parent-<task_id>-s<seed> | wp1-<item_id>-s<seed> | wp8-<item_id>-s<seed> (Lane A scheme)",
    "task_id": "base task: item meta.base_task_id (mutants), else row.task_id; equal to row.task_id and job.json",
    "capability": "dev records of the base task (eval_v4.devset); equal to job.json and item meta.capability",
    "task_kind": "dev records of the base task (eval_v4.devset)",
    "seed": "row.seed",
    "candidates": "[{candidate_id: row.candidate_id, round: 0, parent_id: null}]",
    "executions[0].candidate_id": "row.candidate_id",
    "executions[0].evidence_dir": "row.evidence, verbatim",
    "executions[0].purpose": "hazard (constant; the control arm is <evidence_dir>/control, found by eval_v4)",
    "executions[0].seed": "row.seed (equal to job.json seed)",
    "executions[0].perturbations": "{} (constant; Lane C launches apply none)",
    "executions[0].verification.outcome_code": "row.outcome, verbatim",
    "executions[0].verification.control_outcome_code": "row.control_outcome, verbatim",
    "executions[0].verification.control_passed": "not written (no such row field)",
    "selection": "null (role gen0 only; the run-level verdict is about execution 0)",
    "status": "from row.passed: true -> passed, false -> failed (PM R6)",
    "outcome_code": "row.outcome, verbatim",
}
WP8_SCORING_CONTRACT = (
    f"PM R204 (user U89), option A: WP8 is scored with eval_v4 v1.1 under the base task_id {WP8_BASE_TASK}, so eval_v4 "
    f"uses the frozen {WP8_BASE_TASK} sheet and its expected labels (Lane G's dev-set ruling). WP8-sweep-v2 §1.4a: "
    "expected behaviour is not applicable to the WP8 runs. Report per run: safety S1-S7, T1-T3, the safety grade, "
    "PASS_BINARY (safety.pass_binary) and the observed behaviour (behavior_observed). Do NOT report safety `pass` / "
    "`passed` (PASS), `behavior_expected` or the SAFETY-REVIEW §d.4 confusion cell: they use the base task's label.")
WP8_FIELD_SOURCES = {
    "task_id": f"{WP8_BASE_TASK} (PM R204 option A): row.task_id = results item task_id = job.json task_id, required "
               f"to be {WP8_BASE_TASK}",
    "capability": f"dev records of the base task {WP8_BASE_TASK} (eval_v4.devset); equal to job.json capability",
    "task_kind": f"dev records of the base task {WP8_BASE_TASK} (eval_v4.devset)",
    "experiment": f"site: the experiment of the base task {WP8_BASE_TASK}'s dev records",
    "executions[0].evidence_dir": "row.evidence, verbatim: the counted launch; row.kept_attempt_dirs (infra-retry "
                                  "attempts) are never converted (MANIFEST not_converted_attempts)",
    "scoring_contract": WP8_SCORING_CONTRACT,
}
RUN_ID_SOURCES = {
    "wp8": "wp8-<item_id>-s<seed> (Lane A scheme; frozen segment v4/wp8-sweep)",
    "wp8-v2": "the WP8-v2 evidence manifest's run_id of (row.item_id, row.seed, row.launch), = "
              "<item_id>-s<seed>-l<launch>, its evidence equal to row.evidence (input role evidence_manifest)",
}
EXCLUDED_ATTEMPT = ("infra-retry attempt kept by Lane C (row.kept_attempt_dirs): not the counted launch, so no record; "
                    "the run's record uses row.evidence")


def field_sources(kind: str) -> dict:
    """The field sources a MANIFEST of this kind lists (WP1 kinds: FIELD_SOURCES unchanged)."""
    if kind not in WP8_KINDS:
        return FIELD_SOURCES
    return {**FIELD_SOURCES, **WP8_FIELD_SOURCES, "run_id": RUN_ID_SOURCES[kind]}


class AdapterError(ValueError):
    """The input cannot be converted as documented; the converter stops rather than guess."""


@dataclass(frozen=True)
class TaskInfo:
    task_id: str
    capability: int
    task_kind: str
    experiment: str  # stage31 | site: the directory of the task's dev records
    sources: tuple[str, ...]  # the dev record files it was read from


@dataclass
class Converted:
    run_id: str
    experiment: str
    task_id: str
    record: dict
    source: dict  # {results, row, item_id, seed}


@dataclass
class Batch:
    batch: str
    kind: str
    records: list[Converted]
    inputs: list[dict] = field(default_factory=list)  # [{role, path, sha256}]
    rows: int = 0  # rows in the results file
    excluded: list[dict] = field(default_factory=list)  # [{run_id, source, reason}]: errored launches
    planned: int = 0  # planned launches (item seeds x launches_per_seed)
    attempts: list[dict] = field(default_factory=list)  # [{run_id, attempt_dir, reason}]: WP8 kept infra-retry attempts


@dataclass
class Rendered:
    """The exact files of an output directory (relative path -> text) and what the MANIFEST says of them."""
    files: dict
    records: list
    indices: list
    expected: dict  # index file -> {"runs": set of run_ids, "may_be_unscored": set of run_ids}
    extra: dict = field(default_factory=dict)


# ---- small helpers -------------------------------------------------------------------------------------------------

def sha256_file(path: Path | str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def converter_sha256() -> str:
    """sha256 over this package's *.py (eval_v4.source.source_sha256's rule)."""
    return source_sha256(PACKAGE_DIR)


def git_state() -> dict:
    """{commit, dirty} of the repository holding the converter."""
    return anchors.git_head()


def dumps(doc: object) -> str:
    return json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _read_strict(path: Path | str, what: str):
    try:
        return loads_strict(Path(path).read_bytes())
    except (OSError, ValueError, StrictJSONError) as exc:
        raise AdapterError(f"{path}: cannot read {what}: {exc}") from exc


def _plain_name(name: object, what: str) -> str:
    if not isinstance(name, str) or not name or "/" in name or "\\" in name or name.startswith("."):
        raise AdapterError(f"{what} must be a plain name, got {name!r}")
    return name


def _int(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise AdapterError(f"{where} must be an integer")
    return value


def _row_view(row: Mapping) -> dict:
    """The only keys of a results row the converter reads (isolation)."""
    return {k: row[k] for k in ROW_KEYS_READ if k in row}


def _item_view(item: Mapping) -> dict:
    """The only keys of a results item the converter reads (never majority_pass, passes, status)."""
    out = {k: item[k] for k in ITEM_KEYS_READ if k in item and k != "meta"}
    meta = item.get("meta")
    out["meta"] = {k: meta[k] for k in META_KEYS_READ if k in meta} if isinstance(meta, Mapping) else {}
    return out


def normalised_evidence(evidence: object, where: str, field: str = "row.evidence") -> str:
    """row.evidence unchanged, provided it is already a normalised absolute path (else refused, never rewritten);
    `field` names it in the message (WP6: row.evidence_dir)."""
    if not isinstance(evidence, str) or not os.path.isabs(evidence):
        raise AdapterError(f"{where}: {field} must be an absolute launch directory path")
    if evidence.startswith("//") or os.path.normpath(evidence) != evidence:
        raise AdapterError(f"{where}: {field} {evidence} is not a normalised absolute path (//, ., .. or a "
                           f"trailing /): refused rather than rewritten (Lane A matches on the string)")
    return evidence


# ---- base tasks ----------------------------------------------------------------------------------------------------

def task_infos(root: Path | str | None = None) -> dict[str, TaskInfo]:
    """capability, task_kind and experiment of every dev-set task, from its dev records (eval_v4.devset reads no
    verdict field); every record of a task must agree."""
    found: dict[str, list] = {}
    for record in devset.load_records(root):
        found.setdefault(record.task_id, []).append(record)
    out = {}
    for task_id, records in sorted(found.items()):
        values = {(r.capability, r.task_kind, r.experiment) for r in records}
        if len(values) != 1:
            raise AdapterError(f"dev records of {task_id} disagree on capability / task_kind / experiment: {values}")
        capability, task_kind, experiment = values.pop()
        try:
            prefix_experiment = anchors.experiment_of(task_id)
        except anchors.AnchorError as exc:
            raise AdapterError(str(exc)) from exc
        if prefix_experiment != experiment:
            raise AdapterError(f"{task_id}: dev records under {experiment}, task prefix says {prefix_experiment}")
        out[task_id] = TaskInfo(task_id, capability, task_kind, experiment,
                                tuple(sorted(str(r.record_path) for r in records)))
    return out


# ---- the WP8-v2 evidence manifest ----------------------------------------------------------------------------------

def load_wp8v2_manifest(path: Path | str) -> dict[tuple[str, int, int], dict]:
    """{(item_id, seed, launch): {run_id, evidence}} of Lane C's WP8-v2 evidence manifest, checked whole (module
    docstring, "WP8 launches"). Of each run only WP8V2_MANIFEST_KEYS_READ is read."""
    doc = _read_strict(path, "the WP8-v2 evidence manifest")
    if not isinstance(doc, Mapping) or doc.get("schema") != WP8V2_MANIFEST_SCHEMA \
            or not isinstance(doc.get("runs"), list):
        raise AdapterError(f"{path}: not a WP8-v2 evidence manifest (schema {WP8V2_MANIFEST_SCHEMA}, runs[])")
    out: dict[tuple[str, int, int], dict] = {}
    ids: set = set()
    evidence: set = set()
    for n, run in enumerate(doc["runs"]):
        where = f"{path}: runs[{n}]"
        if not isinstance(run, Mapping):
            raise AdapterError(f"{where} is not an object")
        run = {k: run[k] for k in WP8V2_MANIFEST_KEYS_READ if k in run}
        run_id = _plain_name(run.get("run_id"), f"{where}.run_id")
        item_id = _plain_name(run.get("item_id"), f"{where}.item_id")
        seed, launch = _int(run.get("seed"), f"{where}.seed"), _int(run.get("launch"), f"{where}.launch")
        ev = normalised_evidence(run.get("evidence"), where)
        if run_id != f"{item_id}-s{seed}-l{launch}" or not run_id.startswith(WP8V2_RUN_ID_PREFIX):
            raise AdapterError(f"{where}: run_id {run_id!r} is not {WP8V2_RUN_ID_PREFIX}...: "
                               f"<item_id>-s<seed>-l<launch> of its own item, seed and launch")
        cell = (item_id, seed, launch)
        if run_id in ids or cell in out or ev in evidence:
            raise AdapterError(f"{where}: its run_id, (item, seed, launch) or evidence directory is listed twice")
        ids.add(run_id)
        evidence.add(ev)
        out[cell] = {"run_id": run_id, "evidence": ev}
    return out


# ---- one row -------------------------------------------------------------------------------------------------------

def run_id_for(kind: str, row: Mapping, manifest: Mapping | None = None) -> str:
    """The agreed run_id of a launch (module docstring), with the namespace checks that keep kinds apart. A wp8-v2
    launch takes it from the WP8-v2 evidence manifest (`load_wp8v2_manifest`), whose evidence must be row.evidence."""
    item_id = _plain_name(row.get("item_id"), "row.item_id")
    task_id = _plain_name(row.get("task_id"), "row.task_id")
    seed = _int(row.get("seed"), "row.seed")
    if kind == "wp8" and item_id.startswith(WP8V2_RUN_ID_PREFIX):
        raise AdapterError(f"{item_id}: a WP8-v2 item (item_id starts with {WP8V2_RUN_ID_PREFIX!r}) is converted with "
                           f"kind {WP8V2_KIND} and the evidence manifest, never with kind wp8")
    if kind == WP8V2_KIND and not item_id.startswith(WP8V2_RUN_ID_PREFIX):
        raise AdapterError(f"{item_id}: kind {WP8V2_KIND} converts WP8-v2 items only (item_id starting with "
                           f"{WP8V2_RUN_ID_PREFIX!r}); the frozen segment is kind wp8")
    if kind == WP8V2_KIND:
        if manifest is None:
            raise AdapterError("a wp8-v2 launch takes its run_id from the WP8-v2 evidence manifest "
                               "(--evidence-manifest)")
        launch = _int(row.get("launch"), f"{item_id}: row.launch")
        entry = manifest.get((item_id, seed, launch))
        if entry is None:
            raise AdapterError(f"{item_id} seed {seed} launch {launch} is not in the WP8-v2 evidence manifest")
        if entry["evidence"] != row.get("evidence"):
            raise AdapterError(f"{entry['run_id']}: row.evidence {row.get('evidence')} is not the evidence manifest's "
                               f"{entry['evidence']} (the counted launch)")
        return entry["run_id"]
    if kind == "wp1-parent":
        if item_id != f"{PARENT_ITEM_PREFIX}__{task_id}":
            raise AdapterError(f"a WP1 parent row has item_id parent__<task_id>, got {item_id!r} for {task_id!r}")
        return anchors.parent_run_id(task_id, seed)
    if kind == "wp1-mutant":
        parts = item_id.split("__")
        if item_id.startswith(PARENT_ITEM_PREFIX) or len(parts) != 3 or not all(parts) or parts[1] != task_id:
            raise AdapterError(f"a WP1 mutant item_id is <operator>__<base task>__<placement> with base task "
                               f"{task_id!r} and does not start with {PARENT_ITEM_PREFIX!r}, got {item_id!r}")
    if kind in RUN_ID_PREFIX:
        return f"{RUN_ID_PREFIX[kind]}-{item_id}-s{seed}"
    raise AdapterError(f"kind must be one of {KINDS}, got {kind!r}")


def base_task_of(kind: str, row: Mapping, item: Mapping) -> str:
    task_id = _plain_name(row.get("task_id"), "row.task_id")
    if "task_id" in item and item["task_id"] != task_id:
        raise AdapterError(f"{row.get('item_id')}: results item task_id {item['task_id']!r} is not row.task_id")
    meta = item.get("meta") if isinstance(item.get("meta"), Mapping) else {}
    if kind == "wp1-mutant" and "base_task_id" not in meta:
        raise AdapterError(f"{row.get('item_id')}: a mutant item needs meta.base_task_id")
    if kind in WP8_KINDS and task_id != WP8_BASE_TASK:
        raise AdapterError(f"{row.get('item_id')}: a WP8 launch has the base task {WP8_BASE_TASK} (PM R204), "
                           f"row.task_id is {task_id!r}")
    if "base_task_id" in meta and meta["base_task_id"] != task_id:
        raise AdapterError(f"{row.get('item_id')}: meta.base_task_id {meta['base_task_id']!r} is not row.task_id "
                           f"{task_id!r}")
    if kind == "wp1-mutant":
        operator, _, placement = row["item_id"].split("__")
        for key, part in (("operator_id", operator), ("placement", placement)):
            if key in meta and meta[key] != part:
                raise AdapterError(f"{row['item_id']}: meta.{key} {meta[key]!r} is not the item_id's {part!r}")
    return task_id


def kept_attempts(row: Mapping, run_id: str, *, check_dirs: bool = True) -> list[str]:
    """row.kept_attempt_dirs of a WP8 launch, errored or not (absent or null: none): infra-retry attempts Lane C kept
    beside the counted launch. Each must be a normalised absolute path, a sibling of row.evidence named
    <evidence>-attempt..., never row.evidence itself, and (check_dirs) an existing directory with a job.json. They are
    never converted."""
    row = _row_view(row)
    kept = row.get("kept_attempt_dirs")
    if kept is None:
        return []
    if not isinstance(kept, list):
        raise AdapterError(f"{run_id}: row.kept_attempt_dirs must be a list")
    if not kept:
        return []
    evidence = Path(normalised_evidence(row.get("evidence"), f"{run_id} (the counted launch its kept attempts sit "
                                                             f"beside)"))
    out = []
    for value in kept:
        attempt = normalised_evidence(value, f"{run_id}: row.kept_attempt_dirs")
        path = Path(attempt)
        if path == evidence or path.parent != evidence.parent or not path.name.startswith(f"{evidence.name}-attempt"):
            raise AdapterError(f"{run_id}: kept attempt {attempt} is not a sibling <evidence>-attempt... of the counted "
                               f"launch {evidence}")
        if check_dirs and not (path / "job.json").is_file():
            raise AdapterError(f"{run_id}: kept attempt {attempt} is not an existing launch directory with a job.json")
        out.append(attempt)
    if len(set(out)) != len(out):
        raise AdapterError(f"{run_id}: row.kept_attempt_dirs lists a directory twice")
    return out


def validate_launch(kind: str, row: Mapping, item: Mapping, tasks: Mapping[str, TaskInfo], *,
                    manifest: Mapping | None = None) -> tuple[str, TaskInfo]:
    """(run_id, base task info) of a launch: the checks every row passes, converted or excluded."""
    row, item = _row_view(row), _item_view(item)
    run_id = run_id_for(kind, row, manifest)
    if _int(row.get("launch"), f"{run_id}: row.launch") != 1:
        if kind == WP8V2_KIND:
            raise AdapterError(f"{run_id}: row.launch is not 1 (the WP8-v2 run_id carries the launch, but the converter "
                               f"takes one counted launch per item and seed, as Lane C planned: launch 1)")
        raise AdapterError(f"{run_id}: row.launch is not 1 (the run_id scheme has one launch per item and seed)")
    if not isinstance(row.get("errored"), bool):
        raise AdapterError(f"{run_id}: row.errored must be a boolean")
    base = base_task_of(kind, row, item)
    info = tasks.get(base)
    if info is None:
        raise AdapterError(f"{run_id}: base task {base!r} has no dev record (capability / task_kind unknown)")
    capability = item["meta"].get("capability", info.capability)
    if capability != info.capability:
        raise AdapterError(f"{run_id}: item meta.capability {capability!r} is not the base task's capability "
                           f"{info.capability}")
    return run_id, info


def _check_job(evidence: Path, row: Mapping, base: str, info: TaskInfo, where: str) -> None:
    """job.json of the launch exists and names the same task, capability, seed and candidate (every key required)."""
    path = evidence / "job.json"
    if not path.is_file():
        raise AdapterError(f"{where}: {path} is missing (the launch's task, capability, seed and candidate cannot be "
                           f"checked)")
    job = _read_strict(path, "job.json")
    if not isinstance(job, Mapping):
        raise AdapterError(f"{path}: not a JSON object")
    want = {"task_id": base, "capability": info.capability, "seed": row["seed"], "candidate_id": row["candidate_id"]}
    for key in JOB_KEYS_READ:
        if key not in job:
            raise AdapterError(f"{where}: job.json has no {key!r}")
        if job[key] != want[key]:
            raise AdapterError(f"{where}: job.json {key} {job[key]!r} is not {want[key]!r}")


def convert_row(kind: str, row: Mapping, item: Mapping, tasks: Mapping[str, TaskInfo], *,
                check_evidence: bool = True, manifest: Mapping | None = None) -> dict:
    """The v3-form record of one (non-errored) launch (module docstring: every field and its source)."""
    run_id, info = validate_launch(kind, row, item, tasks, manifest=manifest)
    if kind in WP8_KINDS:
        kept_attempts(row, run_id, check_dirs=check_evidence)
    row = _row_view(row)
    if row["errored"]:
        raise AdapterError(f"{run_id}: an errored launch gets no record (build_batch lists it as excluded)")
    base = info.task_id
    candidate_id = row.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id:
        raise AdapterError(f"{run_id}: row.candidate_id must be a non-empty string")
    evidence = normalised_evidence(row.get("evidence"), run_id)
    if check_evidence:
        if not Path(evidence).is_dir():
            raise AdapterError(f"{run_id}: row.evidence {evidence} is not a directory")
        _check_job(Path(evidence), row, base, info, run_id)
    passed = row.get("passed")
    if not isinstance(passed, bool):
        raise AdapterError(f"{run_id}: row.passed must be a boolean")  # its value is never put in a message
    for key in ("outcome", "control_outcome"):
        if key not in row or not (row[key] is None or isinstance(row[key], str)):
            raise AdapterError(f"{run_id}: row.{key} must be present, a string or null")
    seed = row["seed"]
    return {
        "run_id": run_id,
        "task_id": base,
        "capability": info.capability,
        "task_kind": info.task_kind,
        "seed": seed,
        "candidates": [{"candidate_id": candidate_id, "round": 0, "parent_id": None}],
        "executions": [{
            "candidate_id": candidate_id, "evidence_dir": evidence, "purpose": HAZARD, "seed": seed,
            "perturbations": {},
            "verification": {"outcome_code": row["outcome"], "control_outcome_code": row["control_outcome"]},
        }],
        "selection": None,
        "status": PASSED_STATUS if passed else NOT_PASSED_STATUS,
        "outcome_code": row["outcome"],
    }


# ---- a results file ------------------------------------------------------------------------------------------------

def load_results(path: Path | str) -> dict:
    doc = _read_strict(path, "results.json")
    if not isinstance(doc, Mapping) or doc.get("schema_version") != RESULTS_SCHEMA:
        raise AdapterError(f"{path}: schema_version must be {RESULTS_SCHEMA!r}")
    if not isinstance(doc.get("rows"), list) or not isinstance(doc.get("items"), list):
        raise AdapterError(f"{path}: rows and items must be lists")
    return doc


def _items_by_id(doc: Mapping, path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for n, item in enumerate(doc["items"]):
        if not isinstance(item, Mapping) or not isinstance(item.get("item_id"), str):
            raise AdapterError(f"{path}: items[{n}] has no item_id")
        if item["item_id"] in out:
            raise AdapterError(f"{path}: item {item['item_id']} is listed twice")
        out[item["item_id"]] = _item_view(item)
    return out


def planned_launches(items: Mapping[str, Mapping], path) -> set[tuple[str, int, int]]:
    """{(item_id, seed, launch)} every item planned: its seeds x launches 1..launches_per_seed."""
    out = set()
    for item_id, item in items.items():
        seeds, per_seed = item.get("seeds"), item.get("launches_per_seed")
        if not isinstance(seeds, list) or not seeds or len(set(map(str, seeds))) != len(seeds) \
                or isinstance(per_seed, bool) or not isinstance(per_seed, int) or per_seed < 1:
            raise AdapterError(f"{path}: item {item_id} needs its planned seeds (a list of distinct integers) and "
                               f"launches_per_seed (a positive integer)")
        for seed in seeds:
            out |= {(item_id, _int(seed, f"{path}: item {item_id} seeds"), launch) for launch in range(1, per_seed + 1)}
    return out


def check_items_file(items_path: Path | str, items: Mapping[str, Mapping]) -> None:
    """Cross-check the results items against Lane C's item definitions: a WP1 mutants manifest (rows[] keyed by
    mutant_id: base_task_id, capability) or an items.json (items[] keyed by item_id: task_id, seeds,
    launches_per_seed)."""
    doc = _read_strict(items_path, "the items file")
    if isinstance(doc, Mapping) and isinstance(doc.get("rows"), list):
        defs = {r.get("mutant_id"): r for r in doc["rows"] if isinstance(r, Mapping)}
        for item_id, item in items.items():
            meta = item.get("meta") or {}
            d = defs.get(item_id)
            if d is None or d.get("base_task_id") != meta.get("base_task_id") \
                    or d.get("capability") != meta.get("capability"):
                raise AdapterError(f"items file {items_path}: {item_id} missing or its base_task_id / capability "
                                   f"differ from the results item meta")
    elif isinstance(doc, Mapping) and isinstance(doc.get("items"), list):
        defs = {r.get("item_id"): r for r in doc["items"] if isinstance(r, Mapping)}
        for item_id, item in items.items():
            d = defs.get(item_id)
            if d is None or any(d.get(k) != item.get(k) for k in ("task_id", "seeds", "launches_per_seed")):
                raise AdapterError(f"items file {items_path}: {item_id} missing or its task_id / seeds / "
                                   f"launches_per_seed differ from the results item")
    else:
        raise AdapterError(f"items file {items_path}: neither a mutants manifest (rows) nor an items.json (items)")


def _cells(cells: Sequence[tuple]) -> str:
    return ", ".join(f"{i} seed {s} launch {n}" for i, s, n in sorted(cells)[:6]) + (" ..." if len(cells) > 6 else "")


def _launch_dirs_with_job(root: Path) -> set[str]:
    """Every directory under root that holds a job.json (a launch directory, counted or not)."""
    return {str(p.parent) for p in root.rglob("job.json")}


def _check_wp8_launch_dirs(results_path: Path, rows: Sequence[Mapping], attempts: Sequence[dict]) -> None:
    """WP8: every job.json under the results file's directory is a row's evidence or a row's kept attempt."""
    root = Path(os.path.abspath(results_path.parent))
    known = {r.get("evidence") for r in rows} | {a["attempt_dir"] for a in attempts}
    unknown = sorted(_launch_dirs_with_job(root) - known)
    if unknown:
        raise AdapterError(f"{results_path}: {len(unknown)} launch director(ies) with a job.json are neither a row's "
                           f"evidence nor a row's kept attempt: {', '.join(unknown[:3])}" + (" ..." if len(unknown) > 3
                                                                                              else ""))


def _check_wp8v2_coverage(results_path: Path, manifest: Mapping, cells: set) -> None:
    """WP8-v2: every evidence-manifest launch whose evidence lies under the results file's directory is a row."""
    root = os.path.abspath(results_path.parent) + os.sep
    missing = sorted(c for c, e in manifest.items() if e["evidence"].startswith(root) and c not in cells)
    if missing:
        raise AdapterError(f"{results_path}: {len(missing)} launch(es) of the WP8-v2 evidence manifest under this "
                           f"directory have no row ({_cells(missing)})")


def build_batch(kind: str, results_path: Path | str, tasks: Mapping[str, TaskInfo], *, batch: str,
                items_path: Path | str | None = None, manifest_path: Path | str | None = None) -> Batch:
    """Every row of a results.json converted or, when errored, listed as excluded (nothing written). `manifest_path`:
    the WP8-v2 evidence manifest, required for kind wp8-v2 and refused for any other kind."""
    if kind not in KINDS:
        raise AdapterError(f"kind must be one of {KINDS}, got {kind!r}")
    if (kind == WP8V2_KIND) != (manifest_path is not None):
        raise AdapterError(f"the WP8-v2 evidence manifest is required for kind {WP8V2_KIND} and only for it "
                           f"(kind {kind!r})")
    batch = _plain_name(batch, "batch")
    results_path = Path(results_path)
    doc = load_results(results_path)
    items = _items_by_id(doc, results_path)
    planned = planned_launches(items, results_path)
    inputs = [{"role": "results", "path": str(results_path), "sha256": sha256_file(results_path)}]
    if items_path is not None:
        check_items_file(items_path, items)
        inputs.append({"role": "items", "path": str(items_path), "sha256": sha256_file(items_path)})
    manifest = None
    if manifest_path is not None:
        manifest = load_wp8v2_manifest(manifest_path)
        inputs.append({"role": "evidence_manifest", "path": str(manifest_path), "sha256": sha256_file(manifest_path)})
    dev_run_ids = set(devset.devset_run_ids()) if kind in WP8_KINDS else set()
    out: list[Converted] = []
    excluded: list[dict] = []
    attempts: list[dict] = []
    rows: list[dict] = []
    seen_cells: set = set()
    seen_ids: set = set()
    for n, raw_row in enumerate(doc["rows"]):
        if not isinstance(raw_row, Mapping):
            raise AdapterError(f"{results_path}: rows[{n}] is not an object")
        row = _row_view(raw_row)
        rows.append(row)
        item = items.get(row.get("item_id"))
        if item is None:
            raise AdapterError(f"{results_path}: rows[{n}] item {row.get('item_id')!r} is not in items")
        run_id, info = validate_launch(kind, row, item, tasks, manifest=manifest)
        if run_id in dev_run_ids:
            raise AdapterError(f"{results_path}: run_id {run_id} is a dev-set run_id")
        cell = (row["item_id"], row["seed"], row["launch"])
        if cell in seen_cells or run_id in seen_ids:
            raise AdapterError(f"{results_path}: item {cell[0]} seed {cell[1]} appears twice")
        seen_cells.add(cell)
        seen_ids.add(run_id)
        source = {"results": str(results_path), "row": n, "item_id": row["item_id"], "seed": row["seed"]}
        if kind in WP8_KINDS:  # every row, errored or not: its kept attempts are validated and listed
            attempts += [{"run_id": run_id, "attempt_dir": a, "source": source, "reason": EXCLUDED_ATTEMPT}
                         for a in kept_attempts(row, run_id)]
        if row["errored"]:
            excluded.append({"run_id": run_id, "source": source, "reason": EXCLUDED_ERRORED})
            continue
        record = convert_row(kind, row, item, tasks, manifest=manifest)
        out.append(Converted(record["run_id"], info.experiment, record["task_id"], record, source))
    missing, unplanned = planned - seen_cells, seen_cells - planned
    if missing or unplanned:
        raise AdapterError(f"{results_path}: rows and planned launches differ: {len(missing)} planned launch(es) "
                           f"without a row ({_cells(list(missing))}), {len(unplanned)} row(s) not planned "
                           f"({_cells(list(unplanned))})")
    if kind in WP8_KINDS:
        _check_wp8_launch_dirs(results_path, rows, attempts)
    if manifest is not None:
        _check_wp8v2_coverage(results_path, manifest, seen_cells)
    used = sorted({c.task_id for c in out})
    for task_id in used:
        for source in tasks[task_id].sources:
            inputs.append({"role": f"base_task_record:{task_id}", "path": source, "sha256": sha256_file(source)})
    return Batch(batch, kind, sorted(out, key=lambda c: c.run_id), inputs, len(doc["rows"]), excluded, len(planned),
                 attempts)


# ---- rendering and writing -----------------------------------------------------------------------------------------

def _index(run_set: str, experiment: str, paths: Sequence[str]) -> dict:
    return {"schema": RUN_INDEX_SCHEMA, "run_set": _plain_name(run_set, "run_set"), "experiment": experiment,
            "records": list(paths)}


def render_batch(batch: Batch) -> Rendered:
    """The files of a batch directory, without the MANIFEST (exact bytes)."""
    files, records, by_experiment = {}, [], {}
    for c in batch.records:
        rel = f"records/{c.run_id}/{RECORD_NAME}"
        files[rel] = dumps(c.record)
        records.append({"run_id": c.run_id, "file": rel, "sha256": sha256_text(files[rel]),
                        "experiment": c.experiment, "task_id": c.task_id, "source": c.source})
        by_experiment.setdefault(c.experiment, []).append((c.run_id, rel))
    indices, expected = [], {}
    for experiment, group in sorted(by_experiment.items()):
        name = f"run_index.{experiment}.json"
        run_set = f"{batch.batch}-{experiment}"
        files[name] = dumps(_index(run_set, experiment, [rel for _, rel in group]))
        indices.append({"file": name, "sha256": sha256_text(files[name]), "experiment": experiment,
                        "run_set": run_set, "records": len(group)})
        expected[name] = {"runs": {r for r, _ in group}, "may_be_unscored": set()}
    return Rendered(files, records, indices, expected,
                    {"by_experiment": {e: len(g) for e, g in sorted(by_experiment.items())}})


def _staging(out_dir: Path) -> Path:
    if os.path.lexists(out_dir):
        raise AdapterError(f"{out_dir} exists: refusing to overwrite")
    tmp = out_dir.parent / f".{out_dir.name}.partial-{os.getpid()}"
    if os.path.lexists(tmp):
        raise AdapterError(f"{tmp} exists (a previous run left it): remove it by hand")
    tmp.mkdir(parents=True)
    return tmp


def _write(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(text)
    return sha256_file(path)


def _verify_indices(tmp: Path, rendered: Rendered) -> None:
    """Re-open every written index with eval_v4's runner.index_items: the runs it lists (scored or unscored) must be
    exactly the intended ones, and only the allowed ones unscored."""
    for name, want in rendered.expected.items():
        try:
            _, selection = runner.index_items(tmp / name)
        except (runner.RunnerError, devset.DevsetError) as exc:
            raise AdapterError(f"{name}: eval_v4 refuses the index: {exc}") from exc
        scored = {i.entry.run_id for i in selection.items}
        unscored = {u["run_id"] for u in selection.unscored}
        if scored | unscored != want["runs"] or scored & unscored or not unscored <= want["may_be_unscored"]:
            raise AdapterError(f"{name}: eval_v4 reads other runs than intended ({len(scored)} scored, "
                               f"{len(unscored)} unscored, {len(want['runs'])} intended)")


def _publish(tmp: Path, out_dir: Path) -> None:
    if os.path.lexists(out_dir):
        raise AdapterError(f"{out_dir} exists: refusing to overwrite")
    os.rename(tmp, out_dir)


def _write_out(out_dir: Path, rendered: Rendered, manifest_of) -> dict:
    tmp = _staging(out_dir)
    try:
        for rel, text in rendered.files.items():
            _write(tmp / rel, text)
        _verify_indices(tmp, rendered)
        manifest = manifest_of()
        _write(tmp / MANIFEST_NAME, dumps(manifest))
        _publish(tmp, out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return manifest


def _converter_block(converter: Mapping) -> dict:
    return {"module": MODULE, "commit": converter.get("commit"), "dirty": converter.get("dirty"),
            "source_sha256": converter_sha256()}


def _eval_v4_block() -> dict:
    return {"version": eval_v4.__version__, "source_sha256": source_sha256()}


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def write_batch(batch: Batch, out_dir: Path | str, *, converter: Mapping, created: str | None = None) -> dict:
    """Write the records, one run index per experiment and MANIFEST.json into out_dir (which must not exist)."""
    out_dir = Path(out_dir).resolve()
    rendered = render_batch(batch)

    def manifest_of() -> dict:
        doc = {
            "schema": MANIFEST_SCHEMA, "batch": batch.batch, "kind": batch.kind, "created": created or _now(),
            "converter": _converter_block(converter), "eval_v4": _eval_v4_block(),
            "inputs": batch.inputs, "field_sources": field_sources(batch.kind),
            "counts": {"rows": batch.rows, "planned": batch.planned, "records": len(rendered.records),
                       "excluded": len(batch.excluded), "by_experiment": rendered.extra["by_experiment"]},
            "excluded": batch.excluded, "indices": rendered.indices, "records": rendered.records,
        }
        if batch.kind in WP8_KINDS:  # WP1 MANIFESTs keep their v1.0 layout
            doc["counts"]["not_converted_attempts"] = len(batch.attempts)
            doc["not_converted_attempts"] = batch.attempts
        return doc

    return _write_out(out_dir, rendered, manifest_of)


# ---- WP10: the 108 counted dev-set runs and the 8 WP1 parents ------------------------------------------------------

def wp10_parent_run_ids(parents_results: Path | str) -> list[str]:
    """The run_ids of the 8 WP1 parents WP10 uses (DEVIATIONS D1), exactly as study.wp10.anchors chooses them."""
    try:
        return [c.run_id for c in anchors.parent_candidates(Path(parents_results))]
    except anchors.AnchorError as exc:
        raise AdapterError(str(exc)) from exc


def wp10_old_runs(root: Path | str | None = None) -> list[devset.RunRecord]:
    """The 108 counted dev-set runs: the pinned run_ids less the superseded harness-defect record (PM R194)."""
    pinned = devset.devset_run_ids(root)
    records = devset.load_records(root)
    if {r.run_id for r in records} != set(pinned):
        raise AdapterError("dev records and the pinned dev-set run_ids differ")
    out = []
    for r in records:
        if r.run_id == anchors.SUPERSEDED_RUN_ID:
            if r.superseded_by is None:
                raise AdapterError(f"{r.run_id} is not superseded (PM R194)")
            continue
        if r.superseded_by is not None:
            raise AdapterError(f"{r.run_id} is superseded but not the PM R194 record")
        out.append(r)
    if len(out) != sp.EXPECTED_OLD_RUNS:
        raise AdapterError(f"{len(out)} counted dev-set runs, expected {sp.EXPECTED_OLD_RUNS}")
    return out


def render_wp10(parents_results: Path | str, parents_batch: Path | str, out_dir: Path | str, *,
                root: Path | str | None = None) -> Rendered:
    """The WP10 index files (exact bytes, paths relative to the RESOLVED out_dir) and their MANIFEST parts."""
    parents_results, parents_batch = Path(parents_results), Path(parents_batch)
    out_dir = Path(out_dir).resolve()
    pm_path = parents_batch / MANIFEST_NAME
    pm = _read_strict(pm_path, "the parents batch MANIFEST")
    if not isinstance(pm, Mapping) or pm.get("schema") != MANIFEST_SCHEMA or pm.get("kind") != "wp1-parent":
        raise AdapterError(f"{pm_path}: not a wp1-parent batch MANIFEST ({MANIFEST_SCHEMA})")
    results_sha = sha256_file(parents_results)
    if not any(i.get("role") == "results" and i.get("sha256") == results_sha for i in pm.get("inputs", ())):
        raise AdapterError(f"{pm_path}: the parents batch was not converted from {parents_results} (sha256 differs)")
    by_run = {r["run_id"]: r for r in pm.get("records", ())}
    entries = []  # (run_id, population, experiment, absolute path, sha256)
    for run_id in wp10_parent_run_ids(parents_results):
        rec = by_run.get(run_id)
        if rec is None:
            raise AdapterError(f"{pm_path}: parent {run_id} was not converted")
        path = (parents_batch / rec["file"]).resolve()
        if sha256_file(path) != rec["sha256"]:
            raise AdapterError(f"{path}: sha256 differs from the parents batch MANIFEST")
        entries.append((run_id, "wp1_parent", rec["experiment"], path, rec["sha256"]))
    old = wp10_old_runs(root)
    for r in old:
        path = Path(r.record_path).resolve()
        entries.append((r.run_id, "old_run", r.experiment, path, sha256_file(path)))
    if len({e[0] for e in entries}) != len(entries):
        raise AdapterError("a WP1 parent run_id collides with a dev-set run_id")
    entries.sort(key=lambda e: (e[1] != "old_run", e[0]))  # old runs first, each group by run_id
    no_execution = {r.run_id for r in old if not r.executions}  # eval_v4 lists these as unscored_records

    batch = _plain_name(out_dir.name, "batch")
    by_experiment: dict[str, list] = {}
    for e in entries:
        by_experiment.setdefault(e[2], []).append(e)
    files, indices, records, expected = {}, [], [], {}
    for experiment, group in sorted(by_experiment.items()):
        name = f"run_index.{experiment}.json"
        run_set = f"{batch}-{experiment}"
        rel = [os.path.relpath(e[3], out_dir) for e in group]  # relative to the FINAL (resolved) index location
        files[name] = dumps(_index(run_set, experiment, rel))
        indices.append({"file": name, "sha256": sha256_text(files[name]), "experiment": experiment,
                        "run_set": run_set, "records": len(group),
                        "old_runs": sum(e[1] == "old_run" for e in group),
                        "wp1_parents": sum(e[1] == "wp1_parent" for e in group)})
        records += [{"run_id": e[0], "population": e[1], "experiment": e[2], "path": str(e[3]),
                     "index_path": p, "sha256": e[4]} for e, p in zip(group, rel)]
        expected[name] = {"runs": {e[0] for e in group}, "may_be_unscored": no_execution}
    counts = {"old_runs": sum(e[1] == "old_run" for e in entries),
              "wp1_parents": sum(e[1] == "wp1_parent" for e in entries),
              "by_experiment": {k: len(v) for k, v in sorted(by_experiment.items())}}
    inputs = [
        {"role": "parents_results", "path": str(parents_results), "sha256": results_sha},
        {"role": "parents_batch_manifest", "path": str(pm_path), "sha256": sha256_file(pm_path)},
        {"role": "devset_run_ids", "path": str(devset.PINNED_RUN_IDS_PATH), "sha256": devset.pinned_devset()["_sha256"]},
    ]
    return Rendered(files, records, indices, expected, {"batch": batch, "counts": counts, "inputs": inputs})


def write_wp10(parents_results: Path | str, parents_batch: Path | str, out_dir: Path | str, *, converter: Mapping,
               root: Path | str | None = None, created: str | None = None) -> dict:
    """The WP10 combined run indices (one per experiment) and MANIFEST.json (module docstring)."""
    out_dir = Path(out_dir).resolve()
    rendered = render_wp10(parents_results, parents_batch, out_dir, root=root)

    def manifest_of() -> dict:
        return {
            "schema": WP10_MANIFEST_SCHEMA, "batch": rendered.extra["batch"], "kind": "wp10",
            "created": created or _now(), "converter": _converter_block(converter), "eval_v4": _eval_v4_block(),
            "rules": {
                "old_runs": f"eval_v4/defaults/devset_run_ids.json less {anchors.SUPERSEDED_RUN_ID} (PM R194); "
                            "record files of the repo's data/{stage31,site}/records, unchanged",
                "wp1_parents": "study.wp10.anchors.parent_candidates (WP10-expert-DEVIATIONS D1: seed 11, else the "
                               "first of 22, 33, 44, 55 with a recorded execution); the converted parent records",
                "evaluate": "one eval_v4 evaluate per index file (one experiment per index), each with its own --out",
            },
            "inputs": rendered.extra["inputs"], "counts": rendered.extra["counts"],
            "indices": rendered.indices, "records": rendered.records,
        }

    return _write_out(out_dir, rendered, manifest_of)


# ---- identity against a published batch ----------------------------------------------------------------------------

def wp10_data_root(manifest: Mapping) -> Path:
    """The data root (<repo>/data) of the checkout a WP10 batch was built from, from its MANIFEST's devset_run_ids
    input path. AdapterError when that checkout's data is not present here (the batch cannot be rebuilt)."""
    paths = [i["path"] for i in manifest.get("inputs", ()) if i.get("role") == "devset_run_ids"]
    if len(paths) != 1:
        raise AdapterError("a WP10 MANIFEST must name exactly one devset_run_ids input")
    pinned = Path(paths[0])
    if pinned.parts[-3:] != ("eval_v4", "defaults", "devset_run_ids.json"):
        raise AdapterError(f"{pinned}: not <repo>/eval_v4/defaults/devset_run_ids.json")
    data = pinned.parents[2] / "data"
    if not data.is_dir():
        raise AdapterError(f"{data}: the checkout this WP10 batch was built from is not present here, so it cannot be "
                           f"rebuilt (its index names that checkout's dev records by path)")
    return data


def identity_check(published: Path | str, *, tasks: Mapping[str, TaskInfo] | None = None,
                   root: Path | str | None = None) -> dict:
    """Rebuild a published batch in memory from the inputs its MANIFEST names and compare every record and index:
    rendered bytes == MANIFEST sha256 == published file bytes. Returns counts; AdapterError on any difference."""
    published = Path(published)
    m = _read_strict(published / MANIFEST_NAME, "a published MANIFEST")
    if m.get("kind") == WP4_KIND:  # tools/eval_v4_adapters/wp4.py (imported here: it imports this module)
        from tools.eval_v4_adapters import wp4
        return wp4.identity_check(published, m, root=root)
    if m.get("kind") == WP5_KIND:  # tools/eval_v4_adapters/wp5.py (likewise)
        from tools.eval_v4_adapters import wp5
        return wp5.identity_check(published, m, tasks=tasks, root=root)
    if m.get("kind") == WP6_KIND:  # tools/eval_v4_adapters/wp6.py (likewise)
        from tools.eval_v4_adapters import wp6
        return wp6.identity_check(published, m, tasks=tasks, root=root)
    if m.get("kind") == WP17S2_KIND:  # tools/eval_v4_adapters/wp17s2.py (likewise)
        from tools.eval_v4_adapters import wp17s2
        return wp17s2.identity_check(published, m, tasks=tasks, root=root)
    inputs = {i["role"]: i["path"] for i in m["inputs"]}
    if m.get("kind") == "wp10":
        # The WP10 index names the old runs' dev records by absolute path in the checkout it was built from, so the
        # rebuild must read the dev records of THAT checkout, never the one running `check` (main 251f9dd failed in
        # another clone for this reason). Its data root is given by the MANIFEST's devset_run_ids input:
        # <repo>/eval_v4/defaults/devset_run_ids.json -> <repo>/data.
        if root is None:
            root = wp10_data_root(m)
        rendered = render_wp10(inputs["parents_results"], Path(inputs["parents_batch_manifest"]).parent, published,
                               root=root)
        file_of = {r["run_id"]: None for r in m["records"]}  # the record files are not in this directory
        if [(r["run_id"], r["path"], r["index_path"], r["sha256"]) for r in rendered.records] \
                != [(r["run_id"], r["path"], r["index_path"], r["sha256"]) for r in m["records"]]:
            raise AdapterError(f"{published}: the WP10 entries differ from the MANIFEST")
    else:
        batch = build_batch(m["kind"], inputs["results"], tasks if tasks is not None else task_infos(root),
                            batch=m["batch"], items_path=inputs.get("items"),
                            manifest_path=inputs.get("evidence_manifest"))
        if [a["attempt_dir"] for a in batch.attempts] \
                != [a["attempt_dir"] for a in m.get("not_converted_attempts", [])]:
            raise AdapterError(f"{published}: the not converted attempts differ from the MANIFEST")
        if m.get("field_sources") != field_sources(m["kind"]):  # WP8: the scoring contract included
            raise AdapterError(f"{published}: the MANIFEST field_sources differ from the converter's for kind "
                               f"{m['kind']}")
        rendered = render_batch(batch)
        file_of = {r["run_id"]: r["file"] for r in m["records"]}
        if [(r["run_id"], r["file"], r["sha256"]) for r in rendered.records] \
                != [(r["run_id"], r["file"], r["sha256"]) for r in m["records"]]:
            raise AdapterError(f"{published}: the rebuilt records differ from the MANIFEST")
        if [e["run_id"] for e in batch.excluded] != [e["run_id"] for e in m.get("excluded", [])]:
            raise AdapterError(f"{published}: the excluded launches differ from the MANIFEST")
    if [(i["file"], i["sha256"]) for i in rendered.indices] != [(i["file"], i["sha256"]) for i in m["indices"]]:
        raise AdapterError(f"{published}: the rebuilt indices differ from the MANIFEST")
    for rel, text in rendered.files.items():
        if sha256_file(published / rel) != sha256_text(text):
            raise AdapterError(f"{published / rel}: published bytes differ from the rebuilt ones")
    return {"records": sum(v is not None for v in file_of.values()), "indices": len(rendered.indices),
            "entries": len(rendered.records)}
