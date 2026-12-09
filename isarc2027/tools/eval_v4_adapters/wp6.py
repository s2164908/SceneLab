"""WP6 rerun (Lane C's 27 WP6 cells; WP6-rerun-v1.md 1.1 item 3 and 3, D's answers WP6-C-answers-D-v1.md) -> eval_v4
run indices.

A WP6 run is a Stage-3.1-style run with its own `record.json` (the v3 form eval_v4 reads). Normal runs are indexed IN
PLACE: the run index points at Lane C's record.json, nothing is copied (as /mnt/cold/scenelab-isarc27/eval_v4/indices/
wp7-locked.*.json do). A run ended before Unity by the reachability hook (run-level outcome INFEASIBLE_FOR_ROBOT) has a
record with no execution, which eval_v4 cannot score: Lane C ran one extra "evidence launch" and wrote the marker
`evidence-launch.json`; this converter synthesizes a record whose only execution is that launch (gen0, index 0).

Input: one export (--export, strict JSON, isarc27-v4-wp6-runs/v1; the layout is the one Lane C confirmed, its key names
are the constants below, so that they change in one place). Top level: `schema_version` (required, EXPORT_SCHEMA) and
`rows` (required, a list); every other top-level key (branch, head, runtime_lock_sha256, models_lock_sha256,
unity_project_clean, physics_lock, eval_v4, registration, exporter, counts, notes) is the "header": copied verbatim into
the MANIFEST (`header`, schema_version included), read for nothing else except `head` (below). One row is one ATTEMPT,
not one cell; of a row only ROW_KEYS_READ is read. There is no runs root: a row names its run directory by
`evidence_dir`, a normalised absolute path (else refused, never rewritten) <...>/runs/<run_id>/evidence: basename
`evidence`, parent directory named row.run_id, grandparent named `runs`. The record is <parent of evidence_dir>/
record.json. No raw directory (one per experiment) is hard-coded; only this structure is checked. `--other-export`
(repeatable): another batch's export (the smoke batch); only rows[*].run_id is read, for the check that the two batches
are disjoint (D's answer 3).

Every row: batch == "wp6"; experiment in {stage31, site} and the experiment of the dev records of row.task_id
(convert.task_infos); counted, errored, infeasible_for_robot booleans; cell a string; run_id non-empty, only
[A-Za-z0-9._-], not starting with `.`. counted and not errored -> the run index; counted and errored -> refused; every
other row -> MANIFEST `excluded` with the reason `errored` or `not_counted` and the original row. Index rows: run_ids
pairwise different, at most one row per `cell`, no run_id in eval_v4.devset.devset_run_ids() (R-D10b': a new run must
never be taken for a legacy one), none in any other export.
Attempts of one run_id (a re-opened attempt keeps the run_id, D's answer 3; ALL rows are grouped by run_id, counted or
not): among the rows of a run_id that has several, at most one has errored false, and if there is one it is the counted
row; a row with errored false and counted false whose cell already has a counted row is refused (a re-run because of its
result, forbidden by WP6-rerun-v1.md section 4); an errored row whose evidence_dir is a counted row's is refused (the
official path belongs to the counted attempt; compared after os.path.normpath, and an errored row's evidence_dir must be
an absolute path string). A run_id whose rows are ALL errored stays valid. This NARROWS the wording
of D's answer 3, "exactly one row that is not errored": a cell may use its 3 attempts (section 4) and all of them may
error, which would leave no row that is not errored, and the answer's wording would refuse a legitimate export.

Record of every index row (fail closed): record.json exists and its sha256 is row.record_sha256; its run_id, task_id and
seed (the cell seed) are the row's; its `status` is row.status and its `outcome_code` is row.result_code (compared,
never printed); eval_v4.devset.parse_record reads it.

Normal run (infeasible_for_robot false): row.evidence_launch_dir is null and <evidence_dir>/evidence-launch does not
exist. selected_execution null: runner.unscored_reason(record) is not None (eval_v4 lists the record as unscored).
Otherwise {"role": r, "exec_index": n} (these keys only, n an int, not a bool), devset.entries_of(record) has the entry
(r, n), and r is the role the report uses: `selected` when the record has a selection, else `final` when entries_of
gives one, else `gen0`. The index entry is the original record (path relative to the RESOLVED output directory, so a
symlinked out root still resolves; the runner resolves symlinks too).

Hook run (infeasible_for_robot true): result_code is INFEASIBLE_FOR_ROBOT; selected_execution is exactly
{"role": "gen0", "exec_index": 0} (D's answer 2: the evidence launch is the run's only execution, position 0; a hook
row with no evidence launch is the one exception, below);
evidence_launch_dir is exactly the string <evidence_dir>/evidence-launch. The record has executions [], the key
`selection` present with the value null, and non-empty candidates whose first is round 0 without a parent. The seven
EVIDENCE_FILES exist in the launch
directory (existence only, never read). The marker <launch dir>/evidence-launch.json is strict JSON with exactly the
keys MARKER_KEYS (one more or one less is refused): schema MARKER_SCHEMA; run_id and candidate_id the record's
(candidate_id of candidates[0]); scene_sha256 the launch job.json's; control_scene_sha256 null (then <launch dir>/
control/ must not exist) or a string equal to the scene_sha256 of <launch dir>/control/job.json; not_an_execution and
does_not_change_result the JSON value true (1 is refused); hook an object with exactly code (INFEASIBLE_FOR_ROBOT) and
source (non-empty string); seed an integer, not a bool, equal to job.json's seed (the Unity seed of that launch, D's
answer 1; the cell seed is the record's); created a non-empty string. Of job.json only JOB_KEYS_READ is read; its
task_id and capability are the record's and its candidate_id is the marker's.
Hook sidecar <evidence_dir>/feasibility_hook.json (hook rows only; never read for a normal row): strict JSON with
exactly SIDECAR_KEYS; schema_version SIDECAR_SCHEMA (the key is `schema_version`, not the marker's `schema`); judged
true; feasible false; reason null; candidate_id and scene_sha256 the marker's; capability the record's; the row's
worst_margin_m, pick_margin_m and place_margin_m numbers (not bools) exactly equal to the sidecar's; the marker's
hook.source is the sidecar's hook_source + "@" + h with h exactly 12 lowercase hex that are the first 12 characters
of the export's top-level `head[<row.experiment>]` (head an object keyed by experiment whose value is 40 lowercase hex,
else refused). Its sha256 goes into the MANIFEST run entry (`feasibility_hook_sha256`).
A hook row whose evidence launch failed after the retries (WP6-rerun-v1.md 4: "no evidence", the run's result stays) has
evidence_launch_dir null and no <evidence_dir>/evidence-launch: it is not a refusal but is listed in `excluded` with the
reason `no_evidence_launch` (in no index). Its row and record are checked as every index row's, result_code must be
INFEASIBLE_FOR_ROBOT, selected_execution exactly null (JSON null; anything else, {gen0, 0} included, is refused: with
no evidence launch eval_v4 writes no result file for the run, so Lane C's export has no execution to select and a
{gen0, 0} would point the downstream join at a file that does not exist) and the record the hook record above
(executions [], selection null, candidates[0] a root); the sidecar is checked as above, but with no marker its candidate_id is compared with the
record's candidates[0].candidate_id and scene_sha256 / hook_source are not compared; and
<evidence_dir>/evidence-launch.missing.json (Lane C's note) must exist and be strict JSON (nothing else of it is read);
the excluded entry carries the sha256 of both (`feasibility_hook_sha256`, `evidence_launch_missing_sha256`). A null
evidence_launch_dir with the directory present, or a directory that is incomplete, is refused as above.
Synthesized record, records/<run_id>/record.json, written with convert.dumps (the JSON formatting of every converted
record): the original record's dict unchanged except `executions`, which becomes exactly one item
    {candidate_id: the marker's, evidence_dir: row.evidence_launch_dir verbatim, purpose "hazard", seed: the marker's,
     perturbations {}, verification: {outcome_code: the record's outcome_code, control_outcome_code: null}}
and no other key added or changed. The verify_v3 side is the record's top-level `status` and `outcome_code` (already
there, untouched) and that verification.outcome_code, nothing else. The converter asserts that devset.entries_of of the
synthesized record gives exactly one entry, (gen0, 0).

Output (refused when the batch directory exists; written to a sibling temporary directory and renamed, as convert):
    <out_root>/<batch>/records/<run_id>/record.json     hook runs only (synthesized)
    <out_root>/<batch>/run_index.<experiment>.json      schema eval_v4/run_index/v1, run_set <batch>-<experiment>, only
                                                        experiments that have a run, entries sorted by run_id
    <out_root>/<batch>/MANIFEST.json
No SHA256SUMS file is written: like every converted batch, the MANIFEST carries the sha256 of every record and index
(and of the export, the other exports and the markers). Every index is re-read in the staging directory with eval_v4's
runner.index_items: exactly the intended runs (only a normal run with a null selected_execution may be unscored) and
every hook run is (gen0, 0). MANIFEST: converter commit and source sha256 (as convert), eval_v4, inputs (export, each
other export, the pinned dev set and dev records, with sha256), `header`, per index run {run_id, cell, kind
normal|hook, experiment, the original record's path and sha256, the marker's sha256, the sidecar's
(`feasibility_hook_sha256`) and the synthesized record's sha256 (hook runs; null for a normal run), index},
`excluded` (a `no_evidence_launch` entry also carries `feasibility_hook_sha256` and `evidence_launch_missing_sha256`),
counts {rows, records, normal, hook, excluded, by_experiment}. `identity_check` (`python -m tools.eval_v4_adapters
check`) rebuilds the batch in memory from the inputs the MANIFEST names and compares every byte.

Isolation (ruling W10-2): a record is read as a whole only to copy a hook run's dict as it is; otherwise only the keys
above; of job.json five keys; the sidecar and the missing note only as described. row.status, row.result_code and the
record's status and outcome_code are compared programmatically, never put into an error message or into a MANIFEST run
entry (an excluded attempt row is listed verbatim, as asked).

Other exports of this layout (`Flavor`): tools/eval_v4_adapters/wp17s2.py (WP17 s2, PM R308) runs every rule above with
its own export schema, row batch, MANIFEST kind and schema, default batch name, task infos, rules / field sources and
an extra counts.by_kind; every function here takes the flavor and defaults to WP6, whose output is the constants above.
"""

import hashlib
import os
import re
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from eval_v4 import devset, runner
from eval_v4.jsonio import StrictJSONError, loads_strict
from tools.eval_v4_adapters import convert as C
from tools.eval_v4_adapters import wp5 as W5

KIND = C.WP6_KIND  # "wp6-rerun"
MANIFEST_SCHEMA = "eval_v4_adapters/wp6_manifest/v1"
DEFAULT_BATCH = "wp6-rerun"
# ---- the export layout (confirmed by Lane C; the real file is not delivered yet) -------------------------------------
EXPORT_SCHEMA_KEY = "schema_version"
EXPORT_SCHEMA = "isarc27-v4-wp6-runs/v1"
EXPORT_ROWS_KEY = "rows"
ROW_BATCH = "wp6"
ROW_KEYS_EVERY = ("batch", "experiment", "task_id", "run_id", "cell", "counted", "errored", "infeasible_for_robot")
ROW_KEYS_RUN = ("seed", "status", "result_code", "record_sha256", "selected_execution", "evidence_dir",
                "evidence_launch_dir")  # of a row that enters the run index, besides ROW_KEYS_EVERY
ROW_KEYS_HOOK = ("worst_margin_m", "pick_margin_m", "place_margin_m")  # of a hook row: equal to the sidecar's
ROW_KEYS_READ = ROW_KEYS_EVERY + ROW_KEYS_RUN + ROW_KEYS_HOOK
EXPORT_HEAD_KEY = "head"  # an object {experiment: 40 hex commit} of the export's header
EVIDENCE_NAME = "evidence"  # basename of row.evidence_dir
RUNS_NAME = "runs"  # the name of the directory that holds <run_id>/
RECORD_NAME = C.RECORD_NAME  # <parent of evidence_dir>/record.json
LAUNCH_NAME = "evidence-launch"  # <evidence_dir>/evidence-launch
CONTROL_NAME = "control"
MARKER_NAME = "evidence-launch.json"
MARKER_SCHEMA = "isarc27-wp6-evidence-launch/v1"
MARKER_KEYS = ("schema", "run_id", "candidate_id", "scene_sha256", "control_scene_sha256", "not_an_execution",
               "does_not_change_result", "hook", "seed", "created")
HOOK_KEYS = ("code", "source")
SIDECAR_NAME = "feasibility_hook.json"  # <evidence_dir>/feasibility_hook.json
SIDECAR_SCHEMA = "isarc27-wp6-feasibility-hook/v1"
SIDECAR_KEYS = ("schema_version", "candidate_id", "scene_sha256", "capability", "card_sha256", "hook_source", "judged",
                "feasible", "pick_margin_m", "place_margin_m", "worst_margin_m", "detail", "reason")
MISSING_NAME = "evidence-launch.missing.json"  # <evidence_dir>/: Lane C's note for a hook row with no evidence launch
SOURCE_SUFFIX = re.compile(r"[0-9a-f]{12}")  # the marker's hook.source ends with @<this>
COMMIT = re.compile(r"[0-9a-f]{40}")
HOOK_CODE = "INFEASIBLE_FOR_ROBOT"
HOOK_SELECTED = ("gen0", 0)  # D's answer 2: the evidence launch is execution 0, role gen0
JOB_KEYS_READ = ("scene_sha256", "seed", "task_id", "capability", "candidate_id")
EVIDENCE_FILES = ("job.json", "build_manifest.json", "telemetry/actors.csv", "telemetry/rotations.csv",
                  "contacts.jsonl", "preroll_contacts.jsonl", "safety_events.jsonl")
EXPERIMENTS = devset.EXPERIMENTS  # ("stage31", "site")
RUN_ID = re.compile(r"[A-Za-z0-9._-]+")
NORMAL, HOOK, NO_LAUNCH = "normal", "hook", "no_evidence_launch"
EXCLUDED_ERRORED, EXCLUDED_NOT_COUNTED, EXCLUDED_NO_LAUNCH = "errored", "not_counted", NO_LAUNCH
FIELD_SOURCES = {
    "run": "one export row that is counted and not errored; run_id, cell, experiment, task_id, seed as the row",
    "record": "<parent of row.evidence_dir>/record.json: sha256 == row.record_sha256; run_id, task_id, seed, status == "
              "row.status, outcome_code == row.result_code; read by eval_v4.devset.parse_record",
    "normal.index_entry": "the original record.json, in place (path relative to the resolved batch directory)",
    "normal.selected_execution": "null -> runner.unscored_reason is not None; else {role, exec_index} is an entry of "
                                 "devset.entries_of and role is selected (selection), else final, else gen0",
    "hook.record": "the original record dict with only `executions` replaced by the evidence launch (records/<run_id>/"
                   "record.json, convert.dumps)",
    "hook.executions[0]": "{candidate_id: marker, evidence_dir: row.evidence_launch_dir verbatim, purpose hazard, "
                          "seed: marker (the Unity seed, == job.json seed), perturbations {}, verification: "
                          "{outcome_code: record outcome_code, control_outcome_code: null}}",
    "hook.selected_execution": "{role gen0, exec_index 0} (D's answer 2)",
    "no_evidence_launch.selected_execution": "null (no evidence launch: eval_v4 writes no result file for the run)",
}
RULES = {
    "selection": "counted and not errored -> run index; counted and errored -> refused; every other row -> excluded "
                 "(errored | not_counted) with the original row; a hook row with no evidence launch "
                 "(evidence_launch_dir null, no directory) -> excluded (no_evidence_launch)",
    "attempts": "rows grouped by run_id: at most one not errored, and then it is the counted one; a not errored, not "
                "counted row never shares its cell with a counted row; an errored row never has a counted row's "
                "evidence_dir; a run_id with only errored rows is valid (narrows D's answer 3, see the module "
                "docstring)",
    "locating": "row.evidence_dir: a normalised absolute path <...>/runs/<run_id>/evidence; record = its parent/"
                "record.json; no runs root",
    "disjoint": "index run_ids pairwise different, one row per cell, none in eval_v4's devset_run_ids, none in an "
                "--other-export",
    "hook": "marker exactly " + ", ".join(MARKER_KEYS) + "; seven evidence files present (existence only); evidence_"
            "launch_dir == <evidence_dir>/evidence-launch; the record has no execution and no selection; "
            "<evidence_dir>/feasibility_hook.json: exactly " + ", ".join(SIDECAR_KEYS) + ", judged, not feasible, "
            "agreeing with the marker, the record, the row's margins and the export head; selected_execution is "
            "{gen0, 0}",
    "no_evidence_launch": "a hook row (infeasible_for_robot) with evidence_launch_dir null, no <evidence_dir>/"
                          "evidence-launch and an evidence-launch.missing.json: result_code INFEASIBLE_FOR_ROBOT, "
                          "selected_execution exactly null (no result file exists for the run; {gen0, 0} or any "
                          "other value is refused), the hook record shape (executions [], selection null, "
                          "candidates[0] a root), the sidecar (candidate_id == the record's candidates[0]); "
                          "excluded, in no index",
    "verified": "before publishing, every index is re-read with runner.index_items: exactly the intended runs, a hook "
                "run is (gen0, 0)",
    "evaluate": "one `python -m eval_v4 evaluate --runs <index> --out <its own directory>` per index file",
}


@dataclass(frozen=True)
class Flavor:
    """What differs between exports of this layout (WP6, and WP17 s2 in tools/eval_v4_adapters/wp17s2.py): every
    other rule of this module is the same for all of them. WP6 (the default everywhere) is the constants above."""
    name: str  # in messages only ("the WP6 export", "a WP6 MANIFEST")
    kind: str  # MANIFEST kind (convert.identity_check dispatches on it)
    manifest_schema: str
    default_batch: str
    export_schema: str  # the export's top-level schema_version
    row_batch: str  # every row's `batch`
    task_info: Callable[[Mapping[str, C.TaskInfo], str], C.TaskInfo | None]  # (dev-set task infos, row.task_id)
    unknown_task: str  # the refusal when task_info gives None: "rows[n] <run_id>: task_id '<t>' " + this
    base_role: Callable[[str], str]  # MANIFEST input role of the dev records a task's info was read from
    rules: Mapping
    field_sources: Mapping
    # extra MANIFEST counts["by_kind"] from (the checked counted Runs, {row index: row view} of the counted rows);
    # None (WP6): no such key
    kind_counts: Callable[[Sequence["Run"], Mapping[int, Mapping]], dict] | None = None
    # whose dev records give a row's experiment, in the refusal of a wrong experiment; None (WP6): the row's task_id
    experiment_records: str | None = None


WP6 = Flavor(name="WP6", kind=KIND, manifest_schema=MANIFEST_SCHEMA, default_batch=DEFAULT_BATCH,
             export_schema=EXPORT_SCHEMA, row_batch=ROW_BATCH, task_info=lambda tasks, task_id: tasks.get(task_id),
             unknown_task="has no dev record (its experiment is unknown)",
             base_role=lambda task_id: f"base_task_record:{task_id}", rules=RULES, field_sources=FIELD_SOURCES)


@dataclass
class Run:
    """One index row, checked: what the index and the MANIFEST say of it."""
    row_index: int
    run_id: str
    cell: str
    experiment: str
    task_id: str
    kind: str  # NORMAL | HOOK | NO_LAUNCH (a hook row with no evidence launch: listed as excluded, in no index)
    record_path: Path  # Lane C's record.json (as located, not resolved)
    record_sha256: str
    unscored: bool = False  # a normal run whose selected_execution is null: eval_v4 lists it as unscored
    marker_sha256: str | None = None
    feasibility_hook_sha256: str | None = None
    missing_sha256: str | None = None  # NO_LAUNCH: the sha256 of evidence-launch.missing.json
    synthesized: dict | None = None  # the synthesized record of a hook run


@dataclass
class WP6Batch:
    batch: str
    export: Path
    header: dict  # every top-level key of the export except `rows`, verbatim
    inputs: list
    runs: list  # [Run], sorted by run_id
    excluded: list
    rows: int = 0
    flavor: Flavor = WP6
    by_kind: dict | None = None  # flavor.kind_counts of the counted rows (MANIFEST counts.by_kind); None for WP6


# ---- reading -------------------------------------------------------------------------------------------------------

def _load(path: Path | str, what: str) -> tuple[str, object]:
    """(sha256 of the file, its strictly parsed JSON) from one read of the bytes."""
    try:
        data = Path(path).read_bytes()
        return hashlib.sha256(data).hexdigest(), loads_strict(data)
    except (OSError, ValueError, StrictJSONError) as exc:
        raise C.AdapterError(f"{path}: cannot read {what}: {exc}") from exc


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def read_export(path: Path | str, flavor: Flavor = WP6) -> tuple[str, dict]:
    """(sha256, the export document): schema_version and rows are all that is required of it."""
    sha, doc = _load(path, f"the {flavor.name} export")
    if not isinstance(doc, Mapping) or doc.get(EXPORT_SCHEMA_KEY) != flavor.export_schema:
        raise C.AdapterError(f"{path}: {EXPORT_SCHEMA_KEY} must be {flavor.export_schema!r}")
    if not isinstance(doc.get(EXPORT_ROWS_KEY), list):
        raise C.AdapterError(f"{path}: {EXPORT_ROWS_KEY} must be a list")
    return sha, dict(doc)


def other_run_ids(path: Path | str) -> tuple[str, set[str]]:
    """(sha256, every rows[*].run_id) of another batch's export: nothing else of it is read."""
    sha, doc = _load(path, "an --other-export")
    rows = doc.get(EXPORT_ROWS_KEY) if isinstance(doc, Mapping) else None
    if not isinstance(rows, list) or not all(isinstance(r, Mapping) and _text(r.get("run_id")) for r in rows):
        raise C.AdapterError(f"{path}: not an export: {EXPORT_ROWS_KEY} must be a list of rows that each have a "
                             f"run_id")
    return sha, {r["run_id"] for r in rows}


# ---- one row -------------------------------------------------------------------------------------------------------

def check_row(n: int, raw: object, tasks: Mapping[str, C.TaskInfo], flavor: Flavor = WP6) -> dict:
    """The view (ROW_KEYS_READ) of a row after the checks every row passes, whether it enters the index or not."""
    if not isinstance(raw, Mapping):
        raise C.AdapterError(f"rows[{n}] is not an object")
    row = {k: raw[k] for k in ROW_KEYS_READ if k in raw}
    missing = [k for k in ROW_KEYS_EVERY if k not in row]
    if missing:
        raise C.AdapterError(f"rows[{n}] has no {', '.join(missing)}")
    run_id = row["run_id"]
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id) or run_id.startswith("."):
        raise C.AdapterError(f"rows[{n}]: run_id {run_id!r} must be non-empty, only [A-Za-z0-9._-], not starting "
                             f"with '.'")
    where = f"rows[{n}] {run_id}"
    if row["batch"] != flavor.row_batch:
        raise C.AdapterError(f"{where}: batch must be {flavor.row_batch!r}")
    for key in ("counted", "errored", "infeasible_for_robot"):
        if not isinstance(row[key], bool):
            raise C.AdapterError(f"{where}: {key} must be a boolean")
    if not isinstance(row["cell"], str):
        raise C.AdapterError(f"{where}: cell must be a string")
    info = flavor.task_info(tasks, row["task_id"]) if isinstance(row["task_id"], str) else None
    if info is None:
        raise C.AdapterError(f"{where}: task_id {row['task_id']!r} {flavor.unknown_task}")
    if row["experiment"] not in EXPERIMENTS or row["experiment"] != info.experiment:
        raise C.AdapterError(f"{where}: experiment {row['experiment']!r} is not {info.experiment!r}, the experiment "
                             f"of the dev records of {flavor.experiment_records or info.task_id}")
    return row


def _need(row: Mapping, where: str) -> None:
    """The keys of a row that enters the run index."""
    missing = [k for k in ROW_KEYS_RUN if k not in row]
    if missing:
        raise C.AdapterError(f"{where}: no {', '.join(missing)}")
    if not _text(row["cell"]):
        raise C.AdapterError(f"{where}: cell must be a non-empty string")
    C._int(row["seed"], f"{where}: seed")
    for key in ("status", "result_code", "record_sha256"):
        if not _text(row[key]):
            raise C.AdapterError(f"{where}: {key} must be a non-empty string")


def selected_of(value: object, where: str) -> tuple[str, int] | None:
    """(role, exec_index) of a row's selected_execution (null -> None): exactly these two keys, the index an int."""
    if value is None:
        return None
    if not isinstance(value, Mapping) or set(value) != {"role", "exec_index"} or not _text(value["role"]):
        raise C.AdapterError(f"{where}: selected_execution must be null or {{role, exec_index}} and nothing else")
    return value["role"], C._int(value["exec_index"], f"{where}: selected_execution.exec_index")


def reporting_role(record: devset.RunRecord) -> str:
    """The role the report uses: selected when the record has a selection, else final when entries_of gives one, else
    gen0 (entries_of drops `final` when it is gen0)."""
    if record.selection is not None:
        return "selected"
    return "final" if any(e.role == "final" for e in devset.entries_of(record)) else "gen0"


def _locate(row: Mapping, where: str) -> Path:
    """row.evidence_dir: normalised absolute, <...>/runs/<run_id>/evidence."""
    evidence = Path(C.normalised_evidence(row["evidence_dir"], where, field="row.evidence_dir"))
    if evidence.name != EVIDENCE_NAME or evidence.parent.name != row["run_id"] \
            or evidence.parent.parent.name != RUNS_NAME:
        raise C.AdapterError(f"{where}: row.evidence_dir {evidence} is not <...>/{RUNS_NAME}/<run_id>/{EVIDENCE_NAME} "
                             f"of its own run_id")
    return evidence


def _check_normal(where: str, row: Mapping, record: devset.RunRecord, evidence: Path) -> bool:
    """A normal run; True when eval_v4 will list it as unscored (selected_execution null)."""
    if row["evidence_launch_dir"] is not None:
        raise C.AdapterError(f"{where}: a normal run (infeasible_for_robot false) has evidence_launch_dir null")
    if os.path.lexists(evidence / LAUNCH_NAME):
        raise C.AdapterError(f"{where}: a normal run has no {evidence / LAUNCH_NAME}")
    selected = selected_of(row["selected_execution"], where)
    reason = runner.unscored_reason(record)
    if selected is None:
        if reason is None:
            raise C.AdapterError(f"{where}: selected_execution is null but eval_v4 scores an execution of the record")
        return True
    if reason is not None:
        raise C.AdapterError(f"{where}: selected_execution is given but eval_v4 has no scored execution of the "
                             f"record ({reason})")
    if selected not in {(e.role, e.index) for e in devset.entries_of(record)}:
        raise C.AdapterError(f"{where}: selected_execution {selected[0]} {selected[1]} is not an entry of "
                             f"devset.entries_of(record)")
    if selected[0] != reporting_role(record):
        raise C.AdapterError(f"{where}: selected_execution role {selected[0]!r} is not the record's reporting role "
                             f"{reporting_role(record)!r} (selected, else final, else gen0)")
    return False


def _check_marker(where: str, marker: object, launch: Path, record: devset.RunRecord) -> dict:
    """The evidence-launch marker against the record and the launch's job.json (module docstring)."""
    if not isinstance(marker, Mapping) or set(marker) != set(MARKER_KEYS):
        keys = sorted(set(marker) ^ set(MARKER_KEYS)) if isinstance(marker, Mapping) else "not an object"
        raise C.AdapterError(f"{where}: {MARKER_NAME} must have exactly the keys {MARKER_KEYS} (differing: {keys})")
    if marker["schema"] != MARKER_SCHEMA:
        raise C.AdapterError(f"{where}: {MARKER_NAME} schema must be {MARKER_SCHEMA!r}")
    if marker["run_id"] != record.run_id:
        raise C.AdapterError(f"{where}: {MARKER_NAME} run_id is not the record's")
    if marker["candidate_id"] != record.candidates[0].candidate_id:
        raise C.AdapterError(f"{where}: {MARKER_NAME} candidate_id is not the record's candidates[0].candidate_id")
    for key in ("not_an_execution", "does_not_change_result"):
        if marker[key] is not True:
            raise C.AdapterError(f"{where}: {MARKER_NAME} {key} must be the JSON value true")
    hook = marker["hook"]
    if not isinstance(hook, Mapping) or set(hook) != set(HOOK_KEYS) or hook["code"] != HOOK_CODE \
            or not _text(hook["source"]):
        raise C.AdapterError(f"{where}: {MARKER_NAME} hook must be {{code: {HOOK_CODE}, source: a non-empty "
                             f"string}} and nothing else")
    if not _text(marker["created"]):
        raise C.AdapterError(f"{where}: {MARKER_NAME} created must be a non-empty string")
    C._int(marker["seed"], f"{where}: {MARKER_NAME} seed")
    _, job = _load(launch / "job.json", "the evidence launch's job.json")
    if not isinstance(job, Mapping) or any(k not in job for k in JOB_KEYS_READ):
        raise C.AdapterError(f"{where}: job.json needs {JOB_KEYS_READ}")
    job = {k: job[k] for k in JOB_KEYS_READ}
    if not _text(marker["scene_sha256"]) or marker["scene_sha256"] != job["scene_sha256"]:
        raise C.AdapterError(f"{where}: {MARKER_NAME} scene_sha256 is not job.json's")
    if job["candidate_id"] != marker["candidate_id"]:
        raise C.AdapterError(f"{where}: job.json candidate_id is not the marker's")
    if C._int(job["seed"], f"{where}: job.json seed") != marker["seed"]:
        raise C.AdapterError(f"{where}: {MARKER_NAME} seed is not job.json's seed (the Unity seed of the launch)")
    if job["task_id"] != record.task_id or C._int(job["capability"], f"{where}: job.json capability") \
            != record.capability:
        raise C.AdapterError(f"{where}: job.json task_id / capability are not the record's")
    control = marker["control_scene_sha256"]
    if control is None:
        if os.path.lexists(launch / CONTROL_NAME):
            raise C.AdapterError(f"{where}: control_scene_sha256 is null but {launch / CONTROL_NAME} exists")
    elif _text(control):
        _, control_job = _load(launch / CONTROL_NAME / "job.json", "the control job.json")
        if not isinstance(control_job, Mapping) or control_job.get("scene_sha256") != control:
            raise C.AdapterError(f"{where}: {CONTROL_NAME}/job.json scene_sha256 is not control_scene_sha256")
    else:
        raise C.AdapterError(f"{where}: {MARKER_NAME} control_scene_sha256 must be null or a string")
    return dict(marker)


def synthesize(raw: Mapping, row: Mapping, marker: Mapping, where: str) -> dict:
    """The original record's dict with only `executions` replaced by the evidence launch; asserts that eval_v4 then
    gives exactly one entry, (gen0, 0)."""
    execution = {"candidate_id": marker["candidate_id"], "evidence_dir": row["evidence_launch_dir"],
                 "purpose": devset.HAZARD, "seed": marker["seed"], "perturbations": {},
                 "verification": {"outcome_code": raw["outcome_code"], "control_outcome_code": None}}
    synthesized = {**raw, "executions": [execution]}
    try:
        record = devset.parse_record(synthesized, experiment=row["experiment"],
                                     record_path=Path("records") / row["run_id"] / RECORD_NAME)
        got = [(e.role, e.index) for e in devset.entries_of(record)]
    except devset.DevsetError as exc:
        raise C.AdapterError(f"{where}: eval_v4 cannot read the synthesized record: {exc}") from exc
    if got != [HOOK_SELECTED]:
        raise C.AdapterError(f"{where}: eval_v4 reads the synthesized record as {got}, not [{HOOK_SELECTED}]")
    return synthesized


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _check_hook_source(where: str, source: str, hook_source: object, experiment: str, head: object) -> None:
    """The marker's hook.source is the sidecar's hook_source + "@" + the first 12 characters of head[experiment]."""
    commit = head.get(experiment) if isinstance(head, Mapping) else None
    if not isinstance(commit, str) or not COMMIT.fullmatch(commit):
        raise C.AdapterError(f"{where}: the export's {EXPORT_HEAD_KEY} must be an object with a 40 lowercase hex "
                             f"commit for {experiment}")
    if not _text(hook_source) or not source.startswith(f"{hook_source}@") \
            or not SOURCE_SUFFIX.fullmatch(source[len(hook_source) + 1:]) \
            or source[len(hook_source) + 1:] != commit[:12]:
        raise C.AdapterError(f"{where}: the marker's hook.source is not the sidecar's hook_source + '@' + the first 12 "
                             f"characters of {EXPORT_HEAD_KEY}[{experiment}]")


def check_sidecar(where: str, row: Mapping, record: devset.RunRecord, evidence: Path, marker: Mapping | None,
                  head: object) -> str:
    """<evidence_dir>/feasibility_hook.json of a hook row (module docstring); its sha256. Without a marker (no evidence
    launch) its candidate_id is compared with the record's first candidate instead, and scene_sha256 and hook_source are
    not compared."""
    sha, side = _load(evidence / SIDECAR_NAME, SIDECAR_NAME)
    if not isinstance(side, Mapping) or set(side) != set(SIDECAR_KEYS):
        keys = sorted(set(side) ^ set(SIDECAR_KEYS)) if isinstance(side, Mapping) else "not an object"
        raise C.AdapterError(f"{where}: {SIDECAR_NAME} must have exactly the keys {SIDECAR_KEYS} (differing: {keys})")
    if side["schema_version"] != SIDECAR_SCHEMA:
        raise C.AdapterError(f"{where}: {SIDECAR_NAME} schema_version must be {SIDECAR_SCHEMA!r}")
    if side["judged"] is not True or side["feasible"] is not False or side["reason"] is not None:
        raise C.AdapterError(f"{where}: {SIDECAR_NAME} must say judged true, feasible false, reason null")
    if C._int(side["capability"], f"{where}: {SIDECAR_NAME} capability") != record.capability:
        raise C.AdapterError(f"{where}: {SIDECAR_NAME} capability is not the record's")
    for key in ROW_KEYS_HOOK:
        if not _number(row.get(key)) or not _number(side[key]) or row[key] != side[key]:
            raise C.AdapterError(f"{where}: row.{key} is not a number equal to {SIDECAR_NAME}'s")
    if marker is None:  # no evidence launch: the hook judged the record's first candidate
        if side["candidate_id"] != record.candidates[0].candidate_id:
            raise C.AdapterError(f"{where}: {SIDECAR_NAME} candidate_id is not the record's candidates[0].candidate_id")
    else:
        if side["candidate_id"] != marker["candidate_id"] or side["scene_sha256"] != marker["scene_sha256"]:
            raise C.AdapterError(f"{where}: {SIDECAR_NAME} candidate_id / scene_sha256 are not the marker's")
        _check_hook_source(where, marker["hook"]["source"], side["hook_source"], row["experiment"], head)
    return sha


def _check_hook_row(where: str, row: Mapping, raw: Mapping, record: devset.RunRecord, *, no_launch: bool) -> None:
    """What every hook row has, with or without an evidence launch: result_code, a record with executions [], the key
    selection with the value null and a first candidate that is a root; and selected_execution: {gen0, 0} for a row
    with an evidence launch, exactly null for a no_evidence_launch row (no result file exists for that run)."""
    if row["result_code"] != HOOK_CODE:
        raise C.AdapterError(f"{where}: infeasible_for_robot is true but result_code is not {HOOK_CODE}")
    if no_launch:
        if row["selected_execution"] is not None:
            raise C.AdapterError(f"{where}: a no_evidence_launch hook run's selected_execution is null (with no "
                                 f"evidence launch eval_v4 writes no result file for the run)")
    elif selected_of(row["selected_execution"], where) != HOOK_SELECTED:
        raise C.AdapterError(f"{where}: a hook run's selected_execution is {{role: gen0, exec_index: 0}}")
    first = record.candidates[0] if record.candidates else None
    if raw["executions"] != [] or "selection" not in raw or raw["selection"] is not None or first is None \
            or first.generation != 0 or first.parent_id is not None:
        raise C.AdapterError(f"{where}: a hook run's record has executions [], the key selection with the value null "
                             f"and a non-empty candidates whose first is round 0 without a parent")


def _check_hook(where: str, row: Mapping, raw: Mapping, record: devset.RunRecord, evidence: Path,
                head: object) -> tuple[str, str, dict]:
    """A run ended by the hook, with its evidence launch: the checks of the module docstring; (the marker's sha256, the
    sidecar's sha256, the synthesized record)."""
    launch_dir = f"{evidence}/{LAUNCH_NAME}"
    if row["evidence_launch_dir"] != launch_dir:
        raise C.AdapterError(f"{where}: evidence_launch_dir must be exactly {launch_dir}")
    launch = Path(launch_dir)
    if not launch.is_dir():
        raise C.AdapterError(f"{where}: {launch} is not a directory")
    missing = [name for name in EVIDENCE_FILES if not (launch / name).is_file()]
    if missing:
        raise C.AdapterError(f"{where}: evidence file(s) missing in {launch}: {', '.join(missing)}")
    marker_sha, marker = _load(launch / MARKER_NAME, "the evidence-launch marker")
    marker = _check_marker(where, marker, launch, record)
    sidecar_sha = check_sidecar(where, row, record, evidence, marker, head)
    return marker_sha, sidecar_sha, synthesize(raw, row, marker, where)


def check_run(n: int, row: Mapping, head: object) -> Run:
    """A counted row: the record check, then the normal-run or the hook-run check; the Run it gives (kind NO_LAUNCH for
    a hook row with no evidence launch at all: the caller lists it as excluded). `head` is the export's `head`."""
    run_id = row["run_id"]
    where = f"rows[{n}] {run_id}"
    evidence = _locate(row, where)
    record_path = evidence.parent / RECORD_NAME
    sha, raw = _load(record_path, "record.json")
    if sha != row["record_sha256"]:
        raise C.AdapterError(f"{where}: {record_path} sha256 is not row.record_sha256")
    if not isinstance(raw, Mapping) or raw.get("run_id") != run_id or raw.get("task_id") != row["task_id"] \
            or raw.get("seed") != row["seed"]:
        raise C.AdapterError(f"{where}: the record's run_id, task_id and seed (cell seed) are not the row's")
    if raw.get("status") != row["status"] or raw.get("outcome_code") != row["result_code"]:
        raise C.AdapterError(f"{where}: the record's status / outcome_code are not the row's status / result_code")
    try:
        record = devset.parse_record(raw, experiment=row["experiment"], record_path=record_path)
    except devset.DevsetError as exc:
        raise C.AdapterError(f"{where}: eval_v4 cannot read the record: {exc}") from exc
    common = {"row_index": n, "run_id": run_id, "cell": row["cell"], "experiment": row["experiment"],
              "task_id": record.task_id, "record_path": record_path, "record_sha256": sha}
    if row["infeasible_for_robot"]:
        no_launch = row["evidence_launch_dir"] is None and not os.path.lexists(evidence / LAUNCH_NAME)
        _check_hook_row(where, row, raw, record, no_launch=no_launch)
        if no_launch:
            # the evidence launch failed after the retries: "no evidence", the run's result stays
            sidecar_sha = check_sidecar(where, row, record, evidence, None, head)
            missing_sha, _ = _load(evidence / MISSING_NAME, MISSING_NAME)  # strict JSON, nothing else of it is read
            return Run(**common, kind=NO_LAUNCH, feasibility_hook_sha256=sidecar_sha, missing_sha256=missing_sha)
        marker_sha, sidecar_sha, synthesized = _check_hook(where, row, raw, record, evidence, head)
        return Run(**common, kind=HOOK, marker_sha256=marker_sha, feasibility_hook_sha256=sidecar_sha,
                   synthesized=synthesized)
    return Run(**common, kind=NORMAL, unscored=_check_normal(where, row, record, evidence))


# ---- the export ----------------------------------------------------------------------------------------------------

def _check_attempts(views: Sequence[tuple[int, dict]], picked: Sequence[tuple[int, dict]]) -> None:
    """The rules for several rows of one run_id or one cell (module docstring "Attempts of one run_id"); `views` are
    ALL the checked rows, `picked` the counted ones."""
    groups: dict[str, list] = {}
    for n, row in views:
        groups.setdefault(row["run_id"], []).append((n, row))
    for run_id, group in groups.items():
        live = [(n, r) for n, r in group if not r["errored"]]
        if len(group) > 1 and live and (len(live) > 1 or not live[0][1]["counted"]):
            raise C.AdapterError(f"run_id {run_id}: rows {[n for n, _ in group]} share it, and the rows that are not "
                                 f"errored ({[n for n, _ in live]}) are not just the one counted row")
    cells = {row["cell"]: n for n, row in picked}
    official = {os.path.normpath(row["evidence_dir"]): n for n, row in picked if isinstance(row["evidence_dir"], str)}
    for n, row in views:
        where = f"rows[{n}] {row['run_id']}"
        if not row["counted"] and not row["errored"] and row["cell"] in cells:
            raise C.AdapterError(f"{where}: a not counted row that is not errored has the cell {row['cell']!r} of the "
                                 f"counted rows[{cells[row['cell']]}] (no re-run by result)")
        if row["errored"]:
            evidence = row.get("evidence_dir")
            if not isinstance(evidence, str) or not os.path.isabs(evidence):
                raise C.AdapterError(f"{where}: an errored row needs its evidence_dir, an absolute path string")
            if os.path.normpath(evidence) in official:
                raise C.AdapterError(f"{where}: an errored row has the evidence_dir of the counted "
                                     f"rows[{official[os.path.normpath(evidence)]}] (the official path is the counted "
                                     f"attempt's)")


def build_batch(export_path: Path | str, other_exports: Sequence[Path | str] = (), *, batch: str | None = None,
                tasks: Mapping[str, C.TaskInfo], root: Path | str | None = None, flavor: Flavor = WP6) -> WP6Batch:
    """Every row of the export checked: index runs, hook runs synthesized, the others excluded (nothing written).
    `batch` defaults to the flavor's default batch name (WP6: DEFAULT_BATCH)."""
    batch = C._plain_name(flavor.default_batch if batch is None else batch, "batch")
    export = Path(export_path).resolve()
    export_sha, doc = read_export(export, flavor)
    rows = doc[EXPORT_ROWS_KEY]
    try:
        dev_ids = devset.devset_run_ids(root)
    except devset.DevsetError as exc:
        raise C.AdapterError(str(exc)) from exc
    inputs = [{"role": "export", "path": str(export), "sha256": export_sha}]
    others: dict[str, set] = {}
    for path in other_exports:
        other = Path(path).resolve()
        sha, ids = other_run_ids(other)
        others[str(other)] = ids
        inputs.append({"role": "other_export", "path": str(other), "sha256": sha})
    picked, excluded, seen_tasks, views = [], [], set(), []
    for n, raw in enumerate(rows):
        row = check_row(n, raw, tasks, flavor)
        views.append((n, row))
        seen_tasks.add(row["task_id"])
        if row["counted"] and row["errored"]:
            raise C.AdapterError(f"rows[{n}] {row['run_id']}: counted and errored (an errored attempt is never "
                                 f"counted)")
        if row["counted"]:
            _need(row, f"rows[{n}] {row['run_id']}")
            picked.append((n, row))
        else:
            excluded.append({"row_index": n, "run_id": row["run_id"], "cell": row["cell"],
                             "reason": EXCLUDED_ERRORED if row["errored"] else EXCLUDED_NOT_COUNTED, "row": dict(raw)})
    if not picked:
        raise C.AdapterError(f"{export}: no counted row: nothing to index")
    ids, cells = {}, {}
    for n, row in picked:
        run_id, cell = row["run_id"], row["cell"]
        if run_id in ids:
            raise C.AdapterError(f"rows[{n}]: run_id {run_id} is already the counted run of rows[{ids[run_id]}]")
        ids[run_id] = n
        if cell in cells:
            raise C.AdapterError(f"rows[{n}] {run_id}: cell {cell!r} already has the counted row rows[{cells[cell]}]")
        cells[cell] = n
        if run_id in dev_ids:
            raise C.AdapterError(f"rows[{n}]: run_id {run_id} is a dev-set run_id (a new run is never legacy, "
                                 f"R-D10b')")
        for path, other_ids in others.items():
            if run_id in other_ids:
                raise C.AdapterError(f"rows[{n}]: run_id {run_id} is also in {path}: the two batches must be disjoint")
    _check_attempts(views, picked)
    checked = [check_run(n, row, doc.get(EXPORT_HEAD_KEY)) for n, row in picked]
    runs = sorted((r for r in checked if r.kind != NO_LAUNCH), key=lambda r: r.run_id)
    if not runs:
        raise C.AdapterError(f"{export}: no counted row has a run to index")
    excluded += [{"row_index": r.row_index, "run_id": r.run_id, "cell": r.cell, "reason": EXCLUDED_NO_LAUNCH,
                  "feasibility_hook_sha256": r.feasibility_hook_sha256,
                  "evidence_launch_missing_sha256": r.missing_sha256, "row": dict(rows[r.row_index])}
                 for r in checked if r.kind == NO_LAUNCH]
    excluded.sort(key=lambda e: e["row_index"])
    inputs.append({"role": "devset_run_ids", "path": str(devset.PINNED_RUN_IDS_PATH),
                   "sha256": devset.pinned_devset()["_sha256"]})
    for task_id in sorted(seen_tasks):
        for source in flavor.task_info(tasks, task_id).sources:  # WP6: tasks[task_id], the row's own dev records
            inputs.append({"role": flavor.base_role(task_id), "path": source, "sha256": C.sha256_file(source)})
    header = {k: v for k, v in doc.items() if k != EXPORT_ROWS_KEY}
    by_kind = None if flavor.kind_counts is None else flavor.kind_counts(checked, dict(picked))
    return WP6Batch(batch, export, header, inputs, runs, excluded, len(rows), flavor, by_kind)


# ---- rendering, verifying, writing ---------------------------------------------------------------------------------

def index_name(experiment: str) -> str:
    return f"run_index.{experiment}.json"


def render_batch(b: WP6Batch, out_dir: Path | str) -> C.Rendered:
    """The files of the batch directory (exact bytes; a normal run's record path relative to the RESOLVED out_dir)."""
    out_dir = Path(out_dir).resolve()
    files, entries, groups = {}, [], {}
    for r in b.runs:
        synthesized_sha = None
        if r.kind == HOOK:
            rel = f"records/{r.run_id}/{RECORD_NAME}"
            files[rel] = C.dumps(r.synthesized)
            synthesized_sha = C.sha256_text(files[rel])
        else:
            rel = os.path.relpath(r.record_path.resolve(), out_dir)
        groups.setdefault(r.experiment, []).append((r, rel))
        entries.append({"run_id": r.run_id, "cell": r.cell, "kind": r.kind, "experiment": r.experiment,
                        "task_id": r.task_id, "row": r.row_index, "record": str(r.record_path),
                        "record_sha256": r.record_sha256, "marker_sha256": r.marker_sha256,
                        "feasibility_hook_sha256": r.feasibility_hook_sha256,
                        "synthesized_record": rel if r.kind == HOOK else None,
                        "synthesized_record_sha256": synthesized_sha, "index": index_name(r.experiment),
                        "index_entry": rel})
    indices, expected = [], {}
    for experiment, group in sorted(groups.items()):
        name, run_set = index_name(experiment), f"{b.batch}-{experiment}"
        files[name] = C.dumps(C._index(run_set, experiment, [rel for _, rel in group]))
        indices.append({"file": name, "sha256": C.sha256_text(files[name]), "experiment": experiment,
                        "run_set": run_set, "records": len(group)})
        expected[name] = {"runs": {r.run_id for r, _ in group},
                          "may_be_unscored": {r.run_id for r, _ in group if r.unscored},
                          "hooks": {r.run_id for r, _ in group if r.kind == HOOK}}
    hooks = sum(r.kind == HOOK for r in b.runs)
    counts = {"rows": b.rows, "records": len(b.runs), "normal": len(b.runs) - hooks, "hook": hooks,
              "excluded": len(b.excluded), "by_experiment": {e: len(g) for e, g in sorted(groups.items())}}
    if b.by_kind is not None:  # not for WP6 (its MANIFEST is unchanged)
        counts["by_kind"] = b.by_kind
    return C.Rendered(files, entries, indices, expected, {"counts": counts})


def verify_indices(directory: Path, rendered: C.Rendered) -> None:
    """Re-read every index with eval_v4's runner.index_items: exactly the intended runs (convert._verify_indices) and
    every hook run is its one entry (gen0, 0)."""
    C._verify_indices(directory, rendered)
    for name, want in rendered.expected.items():
        try:
            _, selection = runner.index_items(directory / name)
        except (runner.RunnerError, devset.DevsetError) as exc:
            raise C.AdapterError(f"{name}: eval_v4 refuses the index: {exc}") from exc
        for run_id in sorted(want["hooks"]):
            got = [(i.entry.role, i.entry.index) for i in selection.items if i.entry.run_id == run_id]
            if got != [HOOK_SELECTED]:
                raise C.AdapterError(f"{name}: eval_v4 reads the hook run {run_id} as {got}, not [{HOOK_SELECTED}]")


def manifest_of(b: WP6Batch, rendered: C.Rendered, *, converter: Mapping, created: str | None) -> dict:
    f = b.flavor
    return {
        "schema": f.manifest_schema, "batch": b.batch, "kind": f.kind, "created": created or C._now(),
        "converter": C._converter_block(converter), "eval_v4": C._eval_v4_block(), "inputs": b.inputs,
        "header": b.header, "rules": f.rules, "field_sources": f.field_sources, "counts": rendered.extra["counts"],
        "excluded": b.excluded, "indices": rendered.indices, "runs": rendered.records,
    }


def write_batch(b: WP6Batch, out_dir: Path | str, *, converter: Mapping, created: str | None = None) -> dict:
    """Write the synthesized records, one run index per experiment and MANIFEST.json into out_dir (which must not
    exist), through a sibling temporary directory."""
    out_dir = Path(out_dir).resolve()
    rendered = render_batch(b, out_dir)
    tmp = C._staging(out_dir)
    try:
        for rel, text in rendered.files.items():
            C._write(tmp / rel, text)
        verify_indices(tmp, rendered)
        manifest = manifest_of(b, rendered, converter=converter, created=created)
        C._write(tmp / C.MANIFEST_NAME, C.dumps(manifest))
        C._publish(tmp, out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return manifest


# ---- identity against a published batch ----------------------------------------------------------------------------

def identity_check(published: Path, m: Mapping, *, tasks: Mapping[str, C.TaskInfo] | None = None,
                   root: Path | str | None = None, flavor: Flavor = WP6) -> dict:
    """Rebuild a published WP6 batch (or one of another flavor) from the export (and other exports) its MANIFEST names
    and compare everything but the converter commit, `created` and the eval_v4 block: the inputs by sha256, header,
    counts, rules, runs, excluded rows, indices, and the bytes of every file. Returns counts; AdapterError on any
    difference."""
    if m.get("schema") != flavor.manifest_schema:
        raise C.AdapterError(f"{published}: MANIFEST schema {m.get('schema')!r} is not {flavor.manifest_schema}")
    for key, kind in (("batch", str), ("created", str), ("converter", Mapping), ("inputs", list)):
        if not isinstance(m.get(key), kind):
            raise C.AdapterError(f"{published}: the MANIFEST has no valid {key!r}")
    inputs = m["inputs"]
    if not all(isinstance(i, Mapping) and isinstance(i.get("path"), str) for i in inputs):
        raise C.AdapterError(f"{published}: every MANIFEST input needs a path")
    exports = [i["path"] for i in inputs if i.get("role") == "export"]
    if len(exports) != 1:
        raise C.AdapterError(f"{published}: a {flavor.name} MANIFEST names exactly one export input")
    b = build_batch(exports[0], [i["path"] for i in inputs if i.get("role") == "other_export"], batch=m["batch"],
                    tasks=tasks if tasks is not None else C.task_infos(root), root=root, flavor=flavor)
    rendered = render_batch(b, published)
    want = manifest_of(b, rendered, converter=m["converter"], created=m["created"])
    want.update({k: m.get(k) for k in ("converter", "eval_v4")})  # the checkouts that built it are not compared
    got = dict(m)
    for doc in (want, got):
        doc["inputs"] = [W5._input_key(i) for i in doc["inputs"]]
    if want != got:
        raise C.AdapterError(f"{published}: the rebuilt MANIFEST differs from the published one in: "
                             f"{', '.join(sorted(k for k in set(want) | set(got) if want.get(k) != got.get(k)))}")
    for rel, text in rendered.files.items():
        if C.sha256_file(published / rel) != C.sha256_text(text):
            raise C.AdapterError(f"{published / rel}: published bytes differ from the rebuilt ones")
    verify_indices(Path(published).resolve(), rendered)
    return {"records": sum(r["kind"] == HOOK for r in rendered.records), "indices": len(rendered.indices),
            "entries": len(rendered.records)}
