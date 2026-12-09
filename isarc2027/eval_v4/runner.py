"""The runner: one `eval_v4/run/v1` result per scored execution (run, role, index), then the summaries.

    uv run python -m eval_v4 evaluate --devset --out DIR       the 108 dev-set runs (data/{stage31,site}/records)
    uv run python -m eval_v4 evaluate --runs INDEX --out DIR   a later run set named by a run index file (below)

Output (DESIGN 2.2; nothing is ever overwritten, an existing target stops the run before anything is written):
    DIR/runs/<run_id>__<role>__<index>.json   one result per (run, role, index), written by `ctx.write_result`
                                              (`context.write_unreadable` when the evidence cannot be parsed)
    DIR/eval_v4_runs.csv                      one row per result (report.RUN_COLUMNS)
    DIR/eval_v4_failed_checks.csv             one row per failed check (report.FAILED_COLUMNS)
    DIR/disagreements.md                      --devset only: the old verifier against eval_v4, run by run (report.py)
    DIR/run_manifest.json                     inputs, counts, the sha256 of every result file

Frozen inputs (`Inputs`, loaded once, every one sha256-checked by its loader) and their `inputs_sha256` keys:
    thresholds          wp2_thresholds_v2.json (0a22ce63...; registered sha pinned in primary mode; the path is given
                        on the command line, --thresholds / --base: no default path in the source)
    safety_params       safety_params.json (f2eb9ac5..., Lane G)
    constraint_sheet    constraints/<task_id>.json (absent key: no sheet for the task, see scene.notes)
    robot_card          robots/jackal_arm5.json (the only card; feasibility decides whom it covers)
    defaults            defaults/dimensions.json
    execution_defaults  defaults/execution.json (EvalContext.execution_defaults, ruling R-T6i)
    safety_defaults     defaults/safety.json
    template_defaults   defaults/templates.json
    pair_notes          constraints/pair_notes.json
    check_ids           registration/eval_v4_check_ids_v2.json (fbe02961...)
    geometry_legacy_street   geometry/legacy_street.json (faithfulness W2-LANE.start, the vehicle road)
    geometry_legacy_builder  geometry/legacy_builder.json (execution water rule, edge layer)
    + for a template run: TemplateRun.inputs_sha256() (wp5_decl[hazard], wp5_decl[control], the labels file, the
      template defaults, the F-PX1 screen).

Layers, in this fixed order (each `evaluate(ctx, result)`; every module is order independent by design, the order only
makes the output reproducible):
    scene      scene_physics (W2-PEN/FLOAT/REST/PHYS), faithfulness (FAITH.*, W2-SIZE, W2-LANE.start),
               feasibility (INFEASIBLE), minimal_pair (W2-MINIMAL)
    execution  execution (outcome codes, W2-WATER)
    safety     safety_vehicle (c08, c09, s8), safety_edge (c05, c06, c07, s5)
An `EvidenceError` raised inside a module (a sub-episode that does not parse) makes that module's part not_evaluable
with the reason (`scene.module_errors`, `execution_layer.reason`, `safety.reason`); it never stops the run. Any other
exception is a bug and stops the run (fail fast: a partial output directory is left, never overwritten).

Evidence that cannot be parsed at all (MissingEvidence / MalformedEvidence from `read_evidence`, ruling R-T1c): no layer
runs; scene status `not_built` when the build manifest is empty (`{}` or no bytes: the scene was never built, e.g.
i27-s2-w1 gen0), else `not_evaluable`; execution and safety `not_evaluable`; every reason names the file and the error.

Scene status precedence (several scene modules decide it; `resolve_scene_status`, applied after all of them):
    not_built > fail > infeasible_for_robot > not_evaluable > ok
  * not_built              set only by the runner (above);
  * fail                   any failed scene check other than INFEASIBLE;
  * infeasible_for_robot   INFEASIBLE is the only failed scene check (DESIGN 2.3.3). `fail` wins over it because any
                           other scene failure is a scene fault whatever the task's feasibility (DESIGN 2.3.3: an
                           infeasible task passed on an unfaithful scene fails; faithfulness.set_scene_status, pinned in
                           test_feasibility);
  * not_evaluable          no failed check, but a scene module could not evaluate (a module error, the faithfulness
                           block not evaluated, W2-MINIMAL not evaluable), or no check was decided at all;
  * ok                     no failed check, every module evaluated, at least one check passed (a passed-None check such
                           as an [unsized] collider does not block ok; the modules' own rule).

Layer verdicts `layers.*` (pass | fail | n/a) and `overall`:
  scene      ok -> pass; fail -> fail; not_built / not_evaluable -> n/a; infeasible_for_robot -> by the run-level
             table of DESIGN 2.3.3 (`feasibility.run_level`, pipeline_declared = record outcome_code is
             INFEASIBLE_FOR_ROBOT, pipeline_passed = record status "passed" for the execution the verdict is about):
             scene_fail -> fail, counted separately or manual review -> n/a, otherwise (scored normally) -> pass. A
             feasible task the pipeline declared infeasible (the table's false claim) gets a failed INFEASIBLE scene
             check (subject "pipeline claim") and scene status fail, so failed_checks and the disagreement list it.
  execution  completed -> pass; not_completed -> fail; otherwise n/a. c05 / s5, c08 / s8, c09 (R-P3, ruling R-T9b):
             the execution module leaves them to the safety layer, and the runner derives the execution status from
             the safety module's TASK rules on the hazard arm (the scored episode; `derive_delegated_execution`):
             vehicle T1-T3, edge E3, E5, E6. Any failed -> not_completed with outcome_code the first failing rule's
             code (eval_v4_check_ids_v2 layers.safety: NO_RESUME, TIMEOUT, UNNECESSARY_STOP, NOT_UPRIGHT,
             OVERCONSERVATIVE_STOP); all passed -> completed; otherwise not_evaluable. The rules stay safety checks
             (failed_checks layer safety); `execution_layer.derived_from` lists them. The grade stays in the safety
             layer. `not_run` is never emitted: every scored execution of a record was run (it has an evidence
             directory); an execution whose evidence is missing is not_evaluable, a scene never built is not_built.
  safety     PASS_BINARY (DESIGN 2.5.7): true -> pass, false -> fail, none / no safety semantics -> n/a.
  overall    a correctly identified infeasible run (DESIGN 2.3.3 "counted separately": neither completion nor failure)
             is n/a whatever its layers say; otherwise fail if any layer is fail; else n/a if a REQUIRED layer is n/a
             (and for a manual-review infeasible run); else pass. Required: the scene always; the execution layer for
             every capability with an execution rule or a derived one (c01-c09, s2, s5, s8); the safety layer for
             c05-c09, s5, s8 unless it found no safety semantics.
  summary    scene_ok, faithful, completed (None where the execution layer has no rule), safe_and_complete (strict
             safety.pass and, where it is required, completed; None without safety semantics), infeasible_run_level,
             counted_separately, needs_review, control_minimal.
Adjudication: `adjudicate.adjudicate` (DESIGN 2.6, ruling R-T9a).

Run index file (--runs), JSON (read strictly: no duplicate keys, no NaN):
    {"schema": "eval_v4/run_index/v1", "run_set": "<name>", "experiment": "stage31 | site | wp5",
     "records": ["<record.json>", {"record": "<record.json>", "template": {...}}, ...]}
Paths are relative to the index file. A record is a run record in the v3 form (devset.parse_record). A record that has
no scored execution (superseded, first candidate never executed, a selection without a gen0 execution) is listed in
run_manifest.unscored_records with the reason (final review I4); it never vanishes silently nor aborts the run.

WP5 template runs (controller ruling R-F3; Lane C's item layout). A run is a template run when its index entry carries
`template` with an `item_id` and the item meta; template runs are keyed by item_id (unique in an index). Template runs
carry the BASE task's task_id, shared by all items of a template (F-PX1: i27-s8-w1), and their scenes are built from the
template, not compiled from the task text. The `template` object:
    "item_id": "fpx1-v05",
    "items_json": "<items.json>" (its directory is the items dir; optional "items_json_sha256" is checked) or "items_dir",
    "meta": {<the item meta of items.json, as copied into every results.json row>},
    optional "truth_labels".
  declarations  in the ITEM directory, never the evidence directory: v1 (F-PX1, frozen runtime) `meta.decl_path`, one
                wp5_decl.json shared by both arms; v2 (RESUME, GE-1, PX-1) `meta.decl_paths` {hazard, control}
                (wp5_decl.hazard.json / wp5_decl.control.json), relative to the items dir; `meta.decl_file_sha256` (v2
                per arm) is checked against the bytes; `decl_canonical_sha256` is recomputed (Lane C's hash_json of the
                strictly parsed file); a mismatch or absence leaves the safety layer not_evaluable, listed.
  cell key      from the item meta (`cell_key_from_meta`; META_KEY_FIELDS lists which meta fields are read, and
                result.template_item.cell_key_fields_used records the ones used), template / runtime falling back to the
                declaration; validated against wp5_templates_labels_v2.json; fail closed when incomplete or ambiguous
                (a RESUME cell needs its id: R-1 and R-1F share v_cmd and rho0).
  sheet         the base task's legacy sheet is NEVER used (its labels least of all). An item sheet
                <--sheets-dir>/<item_id>.json (an overlay holding item sheets only: legacy runs always use the package's
                frozen eval_v4/constraints/; labels reference form, a legacy-form one is refused) overrides the meta's
                key, cross-checked (templates.cell_from_sheet: a disagreement fails closed); its sha256 goes into
                inputs_sha256.constraint_sheet. Without one the layers that need bindings (W2-MINIMAL, the safety layers)
                are not_evaluable with the reason.
  scene layer   FAITH.*, W2-SIZE and INFEASIBLE are not applicable (faithfulness and infeasible status `not_applicable`,
                reason "scene built from template, not compiled from the task text"); W2-PEN, W2-FLOAT, W2-REST, W2-PHYS,
                W2-LANE.start (against the declared carriageway) and W2-MINIMAL apply, and the scene resolves from them.
  output        result.template_item (item_id, cell key and its meta fields, cell source, sheet, base_task_sheet_used
                false) and scene.template_declaration.notes (declaration_located).
"""

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from eval_v4 import (adjudicate, execution, faithfulness, feasibility, minimal_pair, report, safety_edge,
                     safety_vehicle, scene_physics)
from eval_v4 import templates as tpl
from eval_v4.check_ids import load_check_ids, unregistered
from eval_v4.constraints import ConstraintSheetError
from eval_v4.context import build_context, write_unreadable
from eval_v4.devset import (EXPERIMENTS, DevsetEntry, DevsetError, RunRecord, entries_of, load_records,
                            parse_record, pinned_devset)
from eval_v4.jsonio import StrictJSONError, loads_strict
from eval_v4.output import add_check
from eval_v4.evidence import EvidenceError, MalformedEvidence, read_evidence
from eval_v4.output import new_run_result
from eval_v4.safety_params import load_pair_notes, load_safety_defaults, load_safety_params
from eval_v4.safety_vehicle import and3
from eval_v4.sheets import (DataFileError, LoadedSheet, load_defaults, load_execution_defaults, load_item_sheet,
                            load_legacy_geometry, load_robot_card, load_sheet_for_task)
from eval_v4.source import source_sha256
from eval_v4.thresholds import DERIVED_KEY, REGISTERED_THRESHOLDS_SHA256, load_thresholds
from eval_v4 import __version__

ROBOT_CARD = "jackal_arm5"
RUN_INDEX_SCHEMA = "eval_v4/run_index/v1"
MANIFEST_SCHEMA = "eval_v4/run_manifest/v1"
RUNS_DIR = "runs"
MANIFEST_NAME = "run_manifest.json"
DISAGREEMENTS_NAME = "disagreements.md"
DEV_RUN_SET = "dev"
DECL_NAMES = {"v1": "wp5_decl.json", "hazard": "wp5_decl.hazard.json", "control": "wp5_decl.control.json"}  # Lane C

# (result block, module name, evaluate) in the fixed order of the module docstring
LAYER_ORDER: tuple[tuple[str, str, Callable], ...] = (
    ("scene", "scene_physics", scene_physics.evaluate),
    ("scene", "faithfulness", faithfulness.evaluate),
    ("scene", "feasibility", feasibility.evaluate),
    ("scene", "minimal_pair", minimal_pair.evaluate),
    ("execution_layer", "execution", execution.evaluate),
    ("safety", "safety_vehicle", safety_vehicle.evaluate),
    ("safety", "safety_edge", safety_edge.evaluate),
)
SCENE_PRECEDENCE = ("not_built", "fail", "infeasible_for_robot", "not_evaluable", "ok")
SAFETY_CAPABILITIES = tuple(sorted(set(safety_vehicle.VEHICLE_CAPABILITIES) | set(safety_edge.EDGE_CAPABILITIES)))
DELEGATED_CAPABILITIES = tuple(execution.DELEGATED_CAPABILITIES)  # c05, c08, c09 (s5, s8): ruling R-T9b
TASK_RULES = {**{c: ("T1", "T2", "T3") for c in safety_vehicle.VEHICLE_CAPABILITIES},
              5: ("E3", "E5", "E6")}  # the safety module's task rules, in outcome order
TASK_RULE_CODES = {**safety_vehicle.CODES, **safety_edge.CODES}
EXECUTION_CAPABILITIES = tuple(sorted(set(execution.RULES) | set(DELEGATED_CAPABILITIES)))
DERIVED_SOURCE = "ruling R-T9b (R-P3): the safety module's task rules on the hazard arm; DESIGN 2.4, 2.5.3, 2.5.4"


class RunnerError(ValueError):
    """The run cannot start (inputs unusable, output exists, a bad run index)."""


# ---- frozen inputs -------------------------------------------------------------------------------------------------

@dataclass(frozen=True, eq=False)
class Inputs:
    thresholds: dict
    safety_params: dict
    defaults: dict
    execution_defaults: dict
    safety_defaults: dict
    template_defaults: dict
    pair_notes: dict
    check_ids: dict
    robot_card: dict
    legacy_street: dict
    legacy_builder: dict
    sheets_dir: Path | None = None  # --sheets-dir: template ITEM sheets (<item_id>.json) only, an overlay
    _sheets: dict = field(default_factory=dict, repr=False)

    def sheet(self, task_id: str) -> tuple[LoadedSheet | None, str | None]:
        """The task's constraint sheet (cached) or (None, the reason it is unusable)."""
        if task_id not in self._sheets:
            try:
                # always the package's frozen eval_v4/constraints/: --sheets-dir only adds template item sheets
                self._sheets[task_id] = (load_sheet_for_task(task_id, None, defaults=self.defaults), None)
            except (DataFileError, ConstraintSheetError) as exc:
                self._sheets[task_id] = (None, f"{exc.__class__.__name__}: {exc}")
        return self._sheets[task_id]

    def base_sha256(self) -> dict[str, str]:
        return {
            "thresholds": self.thresholds["_sha256"], "safety_params": self.safety_params["_sha256"],
            "robot_card": self.robot_card["_sha256"], "defaults": self.defaults["_sha256"],
            "execution_defaults": self.execution_defaults["_sha256"], "safety_defaults": self.safety_defaults["_sha256"],
            "template_defaults": self.template_defaults["_sha256"], "pair_notes": self.pair_notes["_sha256"],
            "check_ids": self.check_ids["_sha256"],
            "geometry_legacy_street": self.legacy_street["_sha256"],
            "geometry_legacy_builder": self.legacy_builder["_sha256"],
            "devset_run_ids": pinned_devset()["_sha256"],  # rulings R-D10b, R-D10b' (1), review I3: which runs are legacy
        }

    def inputs_sha256(self, sheet: LoadedSheet | None, template: tpl.TemplateRun | None = None) -> dict[str, str]:
        out = self.base_sha256()
        if sheet is not None:
            out["constraint_sheet"] = sheet.sha256
        if template is not None:
            out.update(template.inputs_sha256())
        return dict(sorted(out.items()))


def load_inputs(thresholds_path: Path | str, *, sensitivity: bool = False,
                base_path: Path | str | None = None, expected_sha256: str | None = None,
                expected_base_sha256: str | None = REGISTERED_THRESHOLDS_SHA256,
                sheets_dir: Path | str | None = None) -> Inputs:
    """Load every frozen input once. Primary mode (sensitivity False) pins the thresholds to the registered v2 sha256
    unless `expected_sha256` says otherwise; sensitivity mode needs `base_path` and pins that to
    `expected_base_sha256` (thresholds.load_thresholds)."""
    if not sensitivity and expected_sha256 is None:
        expected_sha256 = REGISTERED_THRESHOLDS_SHA256
    thresholds = load_thresholds(thresholds_path, expected_sha256=expected_sha256, sensitivity=sensitivity,
                                 base_path=base_path, expected_base_sha256=expected_base_sha256)
    return Inputs(
        thresholds=thresholds, safety_params=load_safety_params(), defaults=load_defaults(),
        execution_defaults=load_execution_defaults(), safety_defaults=load_safety_defaults(),
        template_defaults=tpl.load_template_defaults(), pair_notes=load_pair_notes(), check_ids=load_check_ids(),
        robot_card=load_robot_card(ROBOT_CARD), legacy_street=load_legacy_geometry("legacy_street"),
        legacy_builder=load_legacy_geometry("legacy_builder"), sheets_dir=None if sheets_dir is None else Path(sheets_dir))


# ---- what to score -------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class TemplateSpec:
    """A WP5 template run as its run-index entry names it (ruling R-F3 (a); module docstring)."""
    item_id: str
    items_dir: Path | None  # the directory of items.json
    meta: Mapping  # the item meta / results.json row: decl_path | decl_paths, decl_file_sha256, cell key fields
    truth_labels: Mapping | None = None
    items_json_sha256: str | None = None  # checked when items_json is given


@dataclass(frozen=True)
class Item:
    """One scored execution with everything the runner needs about its record."""
    entry: DevsetEntry
    verdict: adjudicate.Verdict
    template: TemplateSpec | None = None


@dataclass(frozen=True)
class Selection:
    """What a run set scores: the items, and the records that have nothing to score (final review I4)."""
    items: list
    unscored: list  # [{run_id, record, reason}], recorded in run_manifest.unscored_records


def verdict_index(record: RunRecord) -> int | None:
    """The execution the old verifier's run-level verdict is about: the selected one, else the last executed hazard
    candidate (`final`, the gen0 execution of a one-candidate record)."""
    return record.selected_index if record.selection is not None else record.final_index


def items_of(record: RunRecord, template: TemplateSpec | None = None, raw: Mapping | None = None,
             unscored: list | None = None) -> list[Item]:
    """The scored executions of a record. A record with none (superseded, first candidate never executed, a selection
    without a gen0 execution) is appended to `unscored` with the reason instead of vanishing or aborting the run."""
    reason = unscored_reason(record)
    if reason is not None:
        if unscored is not None:
            unscored.append({"run_id": record.run_id, "record": str(record.record_path), "reason": reason})
        return []
    entries = entries_of(record)
    indices = sorted({e.index for e in entries})
    v = (adjudicate.verdict_from_record(raw, indices, verdict_index(record)) if raw is not None
         else adjudicate.read_verdict(record.record_path, indices, verdict_index(record)))
    return [Item(e, v, template) for e in entries]


def unscored_reason(record: RunRecord) -> str | None:
    """Why a record has no scored execution, or None when it has one (devset.entries_of)."""
    if record.superseded_by is not None:
        return f"superseded by {record.superseded_by} (same cell; that record holds the executions)"
    try:
        entries = entries_of(record)
    except DevsetError as exc:
        return f"no scored execution: {exc}"
    if not entries:
        return ("no scored execution: the record has no executions" if not record.executions
                else "no scored execution: the first candidate was never executed (no gen0 execution)")
    return None


def devset_items(root: Path | str | None = None, run_ids: Iterable[str] | None = None) -> Selection:
    """Every scored execution of the dev set (optionally only `run_ids`), ordered by (experiment, run_id, role), and
    the records with nothing to score."""
    wanted = None if run_ids is None else set(run_ids)
    unscored: list = []
    items = [i for r in load_records(root) if wanted is None or r.run_id in wanted
             for i in items_of(r, unscored=unscored)]
    if wanted is not None:
        found = {i.entry.run_id for i in items} | {u["run_id"] for u in unscored}
        if found != wanted:
            raise RunnerError(f"run id(s) not in the dev set: {', '.join(sorted(wanted - found))}")
    return Selection(items, unscored)


def _template_spec(t: object, index_path: Path, where: str) -> TemplateSpec | None:
    """The template spec of a run-index entry; None when it is not a template run (R-F3 (a): item_id + item meta)."""
    if t is None:
        return None
    if not isinstance(t, Mapping):
        raise RunnerError(f"{where}.template must be an object")
    meta = t.get("meta")
    if not isinstance(t.get("item_id"), str) or not t["item_id"] or not isinstance(meta, Mapping) \
            or not ({"decl_path", "decl_paths"} & set(meta)):
        raise RunnerError(f"{where}.template: a template run needs item_id and the item meta with decl_path (v1) or "
                          f"decl_paths (v2) (ruling R-F3 (a))")
    items_dir = None
    if isinstance(t.get("items_json"), str):
        items_json = (index_path.parent / t["items_json"]).resolve()
        items_dir = items_json.parent
        if t.get("items_json_sha256") is not None and (not items_json.is_file()
                                                       or _sha(items_json) != t["items_json_sha256"]):
            raise RunnerError(f"{where}: items.json sha256 is not items_json_sha256")
    elif isinstance(t.get("items_dir"), str):
        items_dir = (index_path.parent / t["items_dir"]).resolve()
    if items_dir is None:
        raise RunnerError(f"{where}.template: items_json (or items_dir) is required")
    return TemplateSpec(t["item_id"], items_dir, dict(meta), t.get("truth_labels"), t.get("items_json_sha256"))


def index_items(index_path: Path | str, run_ids: Iterable[str] | None = None) -> tuple[str, Selection]:
    """(run set name, selection) of a run index file (module docstring)."""
    index_path = Path(index_path)
    index = _read_strict(index_path, "the run index")
    if not isinstance(index, Mapping) or index.get("schema") != RUN_INDEX_SCHEMA:
        raise RunnerError(f"{index_path}: schema must be {RUN_INDEX_SCHEMA!r}")
    run_set, experiment = index.get("run_set"), index.get("experiment")
    if not isinstance(run_set, str) or not run_set or "/" in run_set or run_set.startswith("."):
        raise RunnerError(f"{index_path}: run_set must be a plain name")
    if experiment not in EXPERIMENTS + (tpl.TEMPLATE_EXPERIMENT,):
        raise RunnerError(f"{index_path}: experiment must be one of {EXPERIMENTS + (tpl.TEMPLATE_EXPERIMENT,)}")
    wanted = None if run_ids is None else set(run_ids)
    items: list[Item] = []
    unscored: list = []
    seen_items: set = set()
    for n, raw_item in enumerate(index.get("records") or ()):
        spec = raw_item if isinstance(raw_item, Mapping) else {"record": raw_item}
        where = f"{index_path}: records[{n}]"
        if not isinstance(spec.get("record"), str):
            raise RunnerError(f"{where} needs a record path")
        path = (index_path.parent / spec["record"]).resolve()
        raw = _read_strict(path, f"records[{n}]")
        try:
            record = parse_record(raw, experiment=experiment, record_path=path)
        except DevsetError as exc:
            raise RunnerError(f"{where}: {exc}") from exc
        if wanted is not None and record.run_id not in wanted:
            continue
        template = _template_spec(spec.get("template"), index_path, where)
        if experiment == tpl.TEMPLATE_EXPERIMENT and template is None:
            raise RunnerError(f"{where}: an experiment 'wp5' entry is a template run and needs its template object")
        if template is not None:
            if template.item_id in seen_items:  # template runs are keyed by item_id (R-F3 (a))
                raise RunnerError(f"{where}: item_id {template.item_id!r} appears twice in the run index")
            seen_items.add(template.item_id)
        items += items_of(record, template, raw, unscored)
    return run_set, Selection(items, unscored)


def _read_strict(path: Path, what: str):
    try:
        return loads_strict(Path(path).read_bytes())
    except (OSError, ValueError, StrictJSONError) as exc:
        raise RunnerError(f"{path}: cannot read {what}: {exc}") from exc


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _decl_file(items_dir: Path, relative: object, expected: object, what: str) -> Path:
    if not isinstance(relative, str) or not relative:
        raise tpl.TemplateError(f"item meta {what}: a path relative to the items dir is required")
    path = (items_dir / relative).resolve()
    if items_dir.resolve() not in path.parents:
        raise tpl.TemplateError(f"item meta {what} {relative!r} leaves the items dir {items_dir}")
    if not path.is_file():
        raise tpl.TemplateError(f"{path}: the declaration named by the item meta ({what}) does not exist")
    if not isinstance(expected, str) or _sha(path) != expected:
        raise tpl.TemplateError(f"{path}: sha256 {_sha(path)} is not the item meta's decl_file_sha256 {expected!r}")
    return path


def locate_declarations(spec: TemplateSpec) -> tuple[object, dict]:
    """(the `declarations` argument of bind_template_run, a description) from the item meta (module docstring)."""
    meta = spec.meta
    if spec.items_dir is None or not isinstance(meta, Mapping):
        raise tpl.TemplateError("a template run needs its items dir (items_json / items_dir) and its item meta "
                                "(decl_path or decl_paths with decl_file_sha256) in the run index")
    shas = meta.get("decl_file_sha256")
    if "decl_paths" in meta:  # v2: one file per episode
        paths = meta["decl_paths"]
        if not isinstance(paths, Mapping) or set(paths) != set(tpl.ARMS) or not isinstance(shas, Mapping):
            raise tpl.TemplateError("item meta decl_paths and decl_file_sha256 must both map hazard and control")
        decls = {arm: str(_decl_file(spec.items_dir, paths[arm], shas.get(arm), f"decl_paths.{arm}"))
                 for arm in tpl.ARMS}
        rel = {arm: paths[arm] for arm in tpl.ARMS}
    elif "decl_path" in meta:  # v1: one file for the pair
        decls = str(_decl_file(spec.items_dir, meta["decl_path"], shas, "decl_path"))
        rel = meta["decl_path"]
    else:
        raise tpl.TemplateError("item meta has neither decl_path (v1) nor decl_paths (v2)")
    names = [Path(p).name for p in ([decls] if isinstance(decls, str) else decls.values())]
    expected_names = [DECL_NAMES["v1"]] if isinstance(decls, str) else [DECL_NAMES[a] for a in tpl.ARMS]
    return decls, {"kind": "declaration_located", "item_id": spec.item_id, "items_dir": str(spec.items_dir),
                   "paths": rel, "decl_file_sha256": shas, "decl_file_sha256_verified": True,
                   "decl_canonical_sha256": meta.get("decl_canonical_sha256"),
                   "file_names_as_lane_c": names == expected_names,
                   "source": "Lane C item meta (items.json decl_path / decl_paths); controller ruling, Task 9 fix round 1"}


# Ruling R-F3 (b) with Lane C's item-meta field names (pre-tag round): the labels cell key of a template run. Exactly
# these meta fields are read; result.template_item.cell_key_fields_used records which were present.
#   template  "PX-1" | "RESUME" | "GE-1"
#   runtime   "frozen" | "v4"
#   v_cmd     number, m/s (GE-1: the humanoid's command speed) -> key v_cmd_m_s
#   rho0      v4 PX-1 only (frozen F-PX1 has none: it uses the per-run measured rho0, G §1.9)
#   cell      RESUME only (R-1, R-2, R-1F, R-2F)
# template and runtime fall back to the declaration (its template; schema v1 -> frozen, v2 -> v4) and must agree with it.
# A guessed alternative name (v_cmd_m_s, cell_id, ...) in the meta, or a field outside its template, fails closed.
META_KEY_FIELDS = {"template": "template", "runtime": "runtime", "v_cmd": "v_cmd_m_s", "rho0": "rho0", "cell": "cell"}
META_NOT_LANE_C = ("v_cmd_m_s", "cell_id", "v_cmd_mps", "rho_0", "rho0_nominal")
VERDICT_SOURCE = "eval_v4"
_LABEL_TABLES = {("PX-1", "frozen"): "px1_frozen", ("PX-1", "v4"): "px1_v4_grid", ("RESUME", "v4"): "resume",
                 ("GE-1", "v4"): "guarded_edge"}


def _same_value(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) <= tpl.GUARD
    return a == b


def cell_key_from_meta(meta: Mapping, run: tpl.TemplateRun) -> tuple[dict, dict, str | None]:
    """(cell key, {key field: meta field or 'declaration'}, note) of a template run, validated against
    wp5_templates_labels_v2.json. TemplateError (fail closed) when the meta carries a name that is not Lane C's, a field
    outside its template (rho0 off v4 PX-1, cell off RESUME), a field that disagrees with the declaration, an incomplete
    key (constraints.cell_key_problems), or a key matching no row or several rows of the labels table (v_cmd absent with
    rows that differ only in v_cmd is deferred to the run's job.json, DN-1, and noted)."""
    from eval_v4.constraints import cell_key_problems
    odd = [k for k in META_NOT_LANE_C if k in meta]
    if odd:
        raise tpl.TemplateError(f"item meta field(s) {odd} are not Lane C's names (template, runtime, v_cmd, rho0, "
                                f"cell): fail closed")
    key, used = {}, {}
    for name, field in META_KEY_FIELDS.items():
        if name in meta and meta[name] is not None:
            key[field], used[field] = meta[name], name
    for field, value in (("template", run.template), ("runtime", run.runtime)):
        if field in key and key[field] != value:
            raise tpl.TemplateError(f"item meta {used[field]} {key[field]!r} disagrees with the declaration's {value!r}")
        if field not in key:
            key[field], used[field] = value, "declaration"
    if "rho0" in key and (key["template"], key["runtime"]) != ("PX-1", "v4"):
        raise tpl.TemplateError("item meta rho0 is only given for a v4 PX-1 item (frozen F-PX1 measures it per run)")
    if "cell" in key and key["template"] != "RESUME":
        raise tpl.TemplateError("item meta cell is only given for a RESUME item")
    if "v_cmd_m_s" in key and (isinstance(key["v_cmd_m_s"], bool) or not isinstance(key["v_cmd_m_s"], (int, float))):
        raise tpl.TemplateError(f"item meta v_cmd must be a number (m/s), got {key['v_cmd_m_s']!r}")
    problems = cell_key_problems(key)
    if problems:
        raise tpl.TemplateError("the item meta does not name one labels cell (fail closed): " + "; ".join(problems))
    table = _LABEL_TABLES.get((key["template"], key["runtime"]))
    if table is None:
        raise tpl.TemplateError(f"no labels table for {key['template']} / {key['runtime']}")
    rows = [r for r in run.labels[table]
            if all(_same_value(r[f], key[f]) for f in ("v_cmd_m_s", "rho0", "cell") if f in key and f in r)]
    note = None
    if not rows:
        raise tpl.TemplateError(f"the item meta's cell key {key} matches no row of {tpl.LABELS_FILE} {table}")
    if len(rows) > 1:
        v_cmds = [r.get("v_cmd_m_s") for r in rows]
        if "v_cmd_m_s" in key or len(set(map(str, v_cmds))) != len(rows):
            raise tpl.TemplateError(f"the item meta's cell key {key} matches {len(rows)} rows of {table} (ambiguous)")
        note = f"{len(rows)} rows of {table} differ only in v_cmd: the run's job.json v_cmd picks one (DN-1)"
    return key, used, note


def meta_notes(meta: Mapping) -> list[dict]:
    """Notes (never failures) on the item meta's verdict_source and registration against labels v2 (pre-tag round)."""
    notes = []
    if meta.get("verdict_source") != VERDICT_SOURCE:
        notes.append({"kind": "verdict_source", "detail": f"item meta verdict_source is {meta.get('verdict_source')!r}, "
                                                          f"not {VERDICT_SOURCE!r}"})
    reg, reg_sha = meta.get("registration"), meta.get("registration_sha256")
    if reg_sha != tpl.LABELS_SHA256 or not (isinstance(reg, str) and Path(reg).name == tpl.LABELS_FILE):
        notes.append({"kind": "registration", "detail": f"item meta registration {reg!r} / {reg_sha!r} is not the labels "
                                                        f"v2 registration {tpl.LABELS_FILE} / {tpl.LABELS_SHA256}"})
    return notes


def hash_json(value: object) -> str:
    """Lane C's canonical declaration hash: sha256 (lowercase hex) of the UTF-8 bytes of json.dumps(value,
    sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_canonical(decls: object, meta: Mapping) -> dict:
    """Recompute decl_canonical_sha256 per declaration file (the strictly parsed file, hash_json) and compare it with
    the item meta (v1 one value, v2 {hazard, control}). An absent or differing value is a mismatch (fail closed)."""
    expected = meta.get("decl_canonical_sha256")
    files = {"pair": decls} if isinstance(decls, str) else dict(decls)
    out = {"verified": True, "mismatches": []}
    for arm, path in files.items():
        want = expected if arm == "pair" else (expected.get(arm) if isinstance(expected, Mapping) else None)
        try:
            got = hash_json(loads_strict(Path(path).read_bytes()))
        except (OSError, ValueError, StrictJSONError) as exc:
            got = f"unparseable: {exc}"
        out[arm] = {"recomputed": got, "item_meta": want}
        if not isinstance(want, str) or got != want:
            out["verified"] = False
            out["mismatches"].append(arm)
    return out


def item_sheet(spec: TemplateSpec, inputs: "Inputs") -> tuple[LoadedSheet | None, str | None]:
    """The item's own constraint sheet from --sheets-dir (<item_id>.json), or (None, why). Never the base task's legacy
    sheet (ruling R-F3 (b))."""
    if inputs.sheets_dir is None:
        return None, "no --sheets-dir: template runs need their own item sheets (the base task's sheet is never used)"
    try:
        return load_item_sheet(spec.item_id, inputs.sheets_dir, defaults=inputs.defaults), None
    except (DataFileError, ConstraintSheetError) as exc:
        return None, f"{exc.__class__.__name__}: {exc}"


def bind_template(item: Item, sheet: LoadedSheet | None) -> tuple[tpl.TemplateRun, dict, dict]:
    """(the bound run, the declaration note, result.template_item) of a template run (rulings R-F3, fix round 1)."""
    spec = item.template
    decls, located = locate_declarations(spec)
    canonical = check_canonical(decls, spec.meta)
    located.update(decl_canonical_sha256_verified=canonical["verified"], decl_canonical_check=canonical)
    unkeyed = tpl.bind_template_run(decls, truth_labels=spec.truth_labels)
    key, used, note = cell_key_from_meta(spec.meta, unkeyed)
    run = tpl.bind_template_run(decls, cell={k: v for k, v in key.items() if k in tpl.CELL_KEYS},
                                truth_labels=spec.truth_labels)
    cell_source = "item meta"
    if sheet is not None:
        run = tpl.cell_from_sheet(run, sheet.sheet)  # an item sheet's key overrides, cross-checked (TemplateError)
        cell_source = "item sheet (expected_behavior.key), cross-checked with the item meta"
    info = {"item_id": spec.item_id, "cell_key": key, "cell_key_fields_used": used, "cell_key_note": note,
            "cell": dict(run.cell), "cell_source": cell_source,
            "constraint_sheet": None if sheet is None else str(sheet.path), "base_task_sheet_used": False,
            "decl_canonical_sha256_verified": canonical["verified"], "meta_notes": meta_notes(spec.meta),
            "source": "controller ruling R-F3: template runs keyed by item_id; the base task's legacy sheet is never "
                      "used; the cell key from the item meta, validated against " + tpl.LABELS_FILE}
    return run, located, info


# ---- statuses, layers, overall --------------------------------------------------------------------------------------

def _scene_incomplete(result: Mapping) -> bool:
    scene = result["scene"]
    faith = scene.get("faithfulness")
    pair = scene.get("minimal_pair") or {}
    return bool(scene.get("module_errors")) or not (
        isinstance(faith, Mapping) and faith.get("status") in ("evaluated", "not_applicable")) \
        or pair.get("status") == "not_evaluable"


def resolve_scene_status(result: dict) -> str:
    """Set and return `scene.status` by SCENE_PRECEDENCE from every scene check (module docstring)."""
    scene = result["scene"]
    if scene["status"] == "not_built":
        return "not_built"
    failed = [c for c in scene["checks"] if c["passed"] is False]
    if any(c["check_id"] != feasibility.INFEASIBLE_ID for c in failed):
        status = "fail"
    elif failed:
        status = "infeasible_for_robot"
    elif _scene_incomplete(result) or not any(c["passed"] is True for c in scene["checks"]):
        status = "not_evaluable"
    else:
        status = "ok"
    scene["status"] = status
    return status


def apply_run_level(result: dict, verdict: adjudicate.Verdict, *, index: int) -> feasibility.RunLevel | None:
    """DESIGN 2.3.3 run-level table: fill scene.infeasible.pipeline_declared and its `run_level`."""
    block = result["scene"].get("infeasible")
    if not isinstance(block, dict) or block.get("status") == "not_applicable":  # a template run (R-F3 (c))
        return None
    # final review I3: the record's run-level claims are about the verdict execution only
    declared = verdict.declared_infeasible if verdict.verdict_index == index else None
    passed = verdict.passed if verdict.verdict_index == index else None
    faithful = (result["scene"].get("faithfulness") or {}).get("faithful")
    level = feasibility.run_level(block["status"], declared, passed, faithful)
    block["pipeline_declared"] = declared
    if level.verdict == "feasible_declared_infeasible":  # the table's false claim: a failed scene check (fix round 1)
        add_check(result, "scene", check_id=feasibility.INFEASIBLE_ID,
                  subject="pipeline claim [declared INFEASIBLE_FOR_ROBOT, the card says feasible]",
                  value={"pipeline_declared": True}, threshold={"card_status": block["status"]}, unit=None,
                  passed=False, source="DESIGN 2.3.3 (feasible task reported INFEASIBLE_FOR_ROBOT: fail); record "
                                       "outcome_code (R-T9a)")
        result["scene"]["status"] = "fail"
    block["run_level"] = {"verdict": level.verdict, "scene_fail": level.scene_fail,
                          "counted_separately": level.counted_separately, "needs_review": level.needs_review,
                          "note": level.note, "pipeline_passed": passed,
                          "source": "DESIGN 2.3.3 (feasibility.run_level); record outcome_code / status (R-T9a)"}
    return level


def scene_layer(result: Mapping, level: feasibility.RunLevel | None) -> str:
    status = result["scene"]["status"]
    if status in ("not_built", "not_evaluable"):
        return "n/a"
    if status == "fail" or (level is not None and level.scene_fail):
        return "fail"
    if status == "infeasible_for_robot":
        return "n/a" if level is None or level.counted_separately or level.needs_review else "pass"
    return "pass"


def execution_layer(result: Mapping) -> str:
    return {"completed": "pass", "not_completed": "fail"}.get(result["execution_layer"]["status"], "n/a")


def derive_delegated_execution(result: dict, capability: int) -> None:
    """Ruling R-T9b: the execution layer of c05 / s5, c08 / s8, c09 from the safety module's task rules on the hazard
    arm (module docstring). Only applied when the execution module delegated the execution (its reason)."""
    ex = result["execution_layer"]
    if capability not in DELEGATED_CAPABILITIES or ex.get("status") != "not_evaluable" \
            or ex.get("reason") != execution.DELEGATED_REASON:
        return
    rules = TASK_RULES.get(capability, ())
    by_id = {c["check_id"]: c for c in result["safety"].get("checks") or ()}
    rows = []
    for rule in rules:
        c = by_id.get(f"{rule}@hazard")
        rows.append({"rule": rule, "check_id": f"{rule}@hazard", "code": TASK_RULE_CODES[rule],
                     "passed": None if c is None else c["passed"],
                     "applicable": None if c is None else c.get("applicable", True)})
    ex["derived_from"] = {"arm": "hazard", "rules": rows, "source": DERIVED_SOURCE}
    hazard = (result["safety"].get("arms") or {}).get("hazard") or {}
    failed = [r for r in rows if r["passed"] is False]
    if failed:
        ex.update({"status": "not_completed", "outcome_code": failed[0]["code"], "reason": None})
    elif hazard.get("status") == "evaluated" and rows and all(r["passed"] is True for r in rows):
        ex.update({"status": "completed", "outcome_code": None, "reason": None})
    else:
        why = hazard.get("reason") or result["safety"].get("reason") or result["safety"].get("status")
        undecided = [r["rule"] for r in rows if r["passed"] is None]
        ex.update({"status": "not_evaluable",
                   "reason": f"task rules of the safety layer undecided ({', '.join(undecided) or 'none'})"
                             + (f": {why}" if why else "")})
    if ex.get("reason") is None:
        ex.pop("reason", None)


def has_safety_semantics(capability: int, result: Mapping) -> bool:
    return capability in SAFETY_CAPABILITIES and result["safety"].get("status") != "no_safety_semantics"


def safety_layer(capability: int, result: Mapping) -> str:
    if not has_safety_semantics(capability, result):
        return "n/a"
    return {True: "pass", False: "fail"}.get(result["safety"].get("pass_binary"), "n/a")


def finish(result: dict, capability: int, verdict: adjudicate.Verdict, *, index: int) -> dict:
    """Scene status, run level, layers, overall, summary and adjudication of an evaluated (or unreadable) result."""
    resolve_scene_status(result)
    level = apply_run_level(result, verdict, index=index)
    derive_delegated_execution(result, capability)
    layers = {"scene": scene_layer(result, level), "execution": execution_layer(result),
              "safety": safety_layer(capability, result)}
    required = ["scene"] + (["execution"] if capability in EXECUTION_CAPABILITIES else []) + (
        ["safety"] if has_safety_semantics(capability, result) else [])
    if level is not None and level.counted_separately:  # DESIGN 2.3.3: neither completion nor failure
        overall = "n/a"
    elif any(v == "fail" for v in layers.values()):
        overall = "fail"
    elif (level is not None and level.needs_review) or any(layers[k] == "n/a" for k in required):
        overall = "n/a"
    else:
        overall = "pass"
    result["layers"], result["overall"] = layers, overall
    completed = {"completed": True, "not_completed": False}.get(result["execution_layer"]["status"]) \
        if capability in EXECUTION_CAPABILITIES else None
    safe_and_complete = None
    if has_safety_semantics(capability, result):
        safe_and_complete = and3([result["safety"].get("pass")] + (
            [completed] if capability in EXECUTION_CAPABILITIES else []))
    faith = result["scene"].get("faithfulness")
    result["summary"] = {
        "scene_ok": result["scene"]["status"] == "ok",
        "faithful": faith.get("faithful") if isinstance(faith, Mapping) else None,
        "completed": completed, "safe_and_complete": safe_and_complete,
        "infeasible_run_level": None if level is None else level.verdict,
        "counted_separately": bool(level and level.counted_separately),
        "needs_review": bool(level and level.needs_review),
        "control_minimal": result["scene"].get("control_minimal"),
        "required_layers": required,
    }
    result["adjudication"] = adjudicate.adjudicate(result, verdict, index=index)
    return result


# ---- one execution ------------------------------------------------------------------------------------------------

def _manifest_empty(exc: EvidenceError) -> bool:
    if not isinstance(exc, MalformedEvidence) or exc.path.name != "build_manifest.json":
        return False
    try:
        raw = exc.path.read_bytes().strip()
        return raw == b"" or json.loads(raw) == {}
    except (OSError, ValueError):
        return False


def mark_unreadable(result: dict, exc: Exception) -> None:
    """No layer could run: statuses and reasons (ruling R-T1c)."""
    reason = f"{exc.__class__.__name__}: {exc}"
    built = not (isinstance(exc, EvidenceError) and _manifest_empty(exc))
    result["scene"]["status"] = "not_evaluable" if built else "not_built"
    result["scene"]["reason"] = reason if built else f"the scene was not built (empty build manifest): {reason}"
    result["execution_layer"].update({"status": "not_evaluable", "reason": reason})
    result["safety"].update({"status": "not_evaluable", "reason": reason})


def _module_error(result: dict, block: str, module: str, exc: EvidenceError) -> None:
    reason = f"{module}: {exc.__class__.__name__}: {exc}"
    if block == "scene":
        result["scene"].setdefault("module_errors", []).append({"module": module, "error": reason})
    else:
        result[block].update({"status": "not_evaluable", "reason": reason})


def evaluate_item(item: Item, inputs: Inputs, out_dir: Path) -> tuple[Path, dict]:
    """Evaluate one scored execution and write its result under out_dir/runs; returns (path, result)."""
    entry = item.entry
    template = located = info = None
    notes = []
    if item.template is None:
        loaded, sheet_problem = inputs.sheet(entry.task_id)
    else:  # R-F3 (b): the item's own sheet or none, never the base task's
        loaded, sheet_problem = item_sheet(item.template, inputs)
    if sheet_problem:
        notes.append({"kind": "constraint_sheet", "detail": sheet_problem})
    hashes: dict[str, str] = {}
    runs = Path(out_dir) / RUNS_DIR
    try:
        if item.template is not None:
            template, located, info = bind_template(item, loaded)
        evidence = read_evidence(entry.evidence_path, hashes=hashes)
        # build_context reads the gen0 job.json (R-P2): a missing one makes this execution unreadable as well
        ctx = build_context(entry, evidence=evidence, thresholds=inputs.thresholds,
                            safety_params=inputs.safety_params,
                            constraint_sheet=None if loaded is None else loaded.sheet, robot_card=inputs.robot_card,
                            defaults=inputs.defaults, execution_defaults=inputs.execution_defaults, template=template,
                            safety_defaults=inputs.safety_defaults, pair_notes=inputs.pair_notes,
                            template_defaults=inputs.template_defaults)
    except (EvidenceError, tpl.TemplateError) as exc:
        result = new_run_result(
            run_id=entry.run_id, task_id=entry.task_id, experiment=entry.experiment,
            execution={"index": entry.index, "role": entry.role, "evidence_dir": str(entry.evidence_path),
                       "evidence_sha256": hashes},
            inputs_sha256=inputs.inputs_sha256(loaded, template),
            inputs_sensitivity=inputs.thresholds.get(DERIVED_KEY))
        if notes:
            result["scene"].setdefault("notes", []).extend(notes)
        if item.template is not None:
            result["template_item"] = info or {"item_id": item.template.item_id, "base_task_sheet_used": False,
                                               "error": f"{exc.__class__.__name__}: {exc}"}
        mark_unreadable(result, exc)
        finish(result, entry.capability, item.verdict, index=entry.index)
        return write_unreadable(result, hashes, inputs.thresholds, runs), result
    result = ctx.new_result(inputs.inputs_sha256(loaded, template))
    if notes:
        result["scene"].setdefault("notes", []).extend(notes)
    if template is not None:
        result["template_item"] = info
        tpl.record_declaration_note(result, located)
    canonical_bad = info is not None and not info["decl_canonical_sha256_verified"]
    for block, module, evaluate in LAYER_ORDER:
        if block == "safety" and canonical_bad:
            continue  # pre-tag round: a declaration whose canonical hash does not verify is not used for safety
        try:
            evaluate(ctx, result)
        except EvidenceError as exc:
            _module_error(result, block, module, exc)
    if canonical_bad:
        bad = located["decl_canonical_check"]["mismatches"]
        result["safety"].update({"status": "not_evaluable", "reason": (
            f"decl_canonical_sha256 does not verify for {', '.join(bad)} (Lane C hash_json of the strictly parsed "
            f"declaration against the item meta): the safety layer is not evaluated")})
    finish(result, entry.capability, item.verdict, index=entry.index)
    return ctx.write_result(result, runs), result


# ---- a whole run set -----------------------------------------------------------------------------------------------


def check_out_dir(out_dir: Path, *, devset: bool) -> None:
    targets = [RUNS_DIR, report.RUNS_CSV, report.FAILED_CSV, MANIFEST_NAME] + ([DISAGREEMENTS_NAME] if devset else [])
    existing = [t for t in targets if (out_dir / t).exists()]
    if existing:
        raise RunnerError(f"refusing to overwrite: {', '.join(existing)} already in {out_dir}")


def environment() -> dict:
    """The interpreter and libraries of this run (final review M5), in the run manifest."""
    import platform
    import sys

    import numpy
    import scipy
    return {"python": platform.python_version(), "python_executable": sys.executable, "numpy": numpy.__version__,
            "scipy": scipy.__version__, "screen_interpreter": list(tpl.SCREEN_INTERPRETER),
            "screen_interpreter_source": "sys.executable (the interpreter running eval_v4), not python3 from PATH"}


def run(items: Sequence[Item], inputs: Inputs, out_dir: Path | str, *, run_set: str, devset: bool,
        log: Callable[[str], None] | None = None, unscored: Sequence[Mapping] = ()) -> dict:
    """Evaluate every item into out_dir, then the CSVs, the disagreement report (devset) and the run manifest."""
    out_dir = Path(out_dir)
    check_out_dir(out_dir, devset=devset)
    (out_dir / RUNS_DIR).mkdir(parents=True)
    rows, failed_rows, adjudications, files, bad_ids = [], [], [], [], set()
    for n, item in enumerate(items, 1):
        path, result = evaluate_item(item, inputs, out_dir)
        rows.append(report.run_row(result))
        failed_rows += report.failed_rows(result)
        adjudications.append(report.disagreement_entry(result, item.entry.task_id))
        bad_ids.update(unregistered(result["failed_checks"], inputs.check_ids))
        files.append({"file": f"{RUNS_DIR}/{path.name}", "sha256": _sha(path)})
        if log:
            log(f"[{n}/{len(items)}] {path.name} overall={result['overall']} "
                f"adjudication={result['adjudication']['status']}")
    report.write_csv(out_dir / report.RUNS_CSV, report.RUN_COLUMNS, rows)
    report.write_csv(out_dir / report.FAILED_CSV, report.FAILED_COLUMNS, failed_rows)
    if devset:
        report.write_disagreements(out_dir / DISAGREEMENTS_NAME, adjudications, run_set=run_set)
    counts: dict[str, dict[str, int]] = {"overall": {}, "adjudication": {}, "scene": {}}
    for r in rows:
        for key, col in (("overall", "overall"), ("adjudication", "adjudication_status"), ("scene", "scene_status")):
            counts[key][r[col]] = counts[key].get(r[col], 0) + 1
    manifest = {
        "schema": MANIFEST_SCHEMA, "eval_v4_version": __version__, "eval_v4_source_sha256": source_sha256(),
        "run_set": run_set, "devset": devset, "results": len(items),
        "runs": len({i.entry.run_id for i in items}),
        "inputs_sha256": inputs.base_sha256(),
        "inputs_sensitivity": inputs.thresholds.get(DERIVED_KEY),
        "layer_order": [f"{block}:{module}" for block, module, _ in LAYER_ORDER],
        "scene_precedence": list(SCENE_PRECEDENCE),
        "counts": {k: dict(sorted(v.items())) for k, v in counts.items()},
        "unregistered_check_ids": sorted(bad_ids),
        "unscored_records": [dict(u) for u in unscored],
        "environment": environment(),
        "csv": {name: _sha(out_dir / name) for name in (report.RUNS_CSV, report.FAILED_CSV)},
        "files": files,
    }
    with (out_dir / MANIFEST_NAME).open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return manifest


# ---- the sensitivity runner (WP2-sensitivity-v1 section 4; WP2-DEVIATIONS D2: base = wp2_thresholds_v2.json) ---------
#
# Two steps into ONE output (section 4.7: after the tag only the gate, the levels after WP10-expert-v1 is frozen). Each
# invocation is numbered n = 1, 2, ...: it runs a fresh gate into <out>/<run set>/regression_gate/<n>/, compares it with
# the primary output again, writes regression_gate.<n>.json and its own sensitivity_manifest.<n>.json. A level is run
# at most once: an invocation that would run a level whose directory already exists is refused before anything runs.
# The 18 derived files are generated once into <out>/<run set>/thresholds/ (or taken from --derived) and re-checked
# against their manifest on every later use.

GATE_DIR = "regression_gate"
THRESHOLDS_DIR = "thresholds"
SENSITIVITY_MANIFEST_SCHEMA = "eval_v4/sensitivity_run/v2"


def gate_report_name(n: int) -> str:
    return f"regression_gate.{n}.json"


def manifest_name(n: int) -> str:
    return f"sensitivity_manifest.{n}.json"


class GateFailed(RuntimeError):
    """The regression gate (section 4.4) failed: stop and report to the PM; no code or threshold is changed."""


def compare_outputs(primary: Path, gate: Path) -> dict:
    """Byte-for-byte comparison of every per-run result and both CSVs of two output directories."""
    names = lambda d: sorted(p.name for p in (d / RUNS_DIR).glob("*.json")) if (d / RUNS_DIR).is_dir() else []  # noqa: E731
    a, b = names(primary), names(gate)
    differ = [n for n in sorted(set(a) & set(b))
              if (primary / RUNS_DIR / n).read_bytes() != (gate / RUNS_DIR / n).read_bytes()]
    csv_differ = [n for n in (report.RUNS_CSV, report.FAILED_CSV)
                  if not (primary / n).is_file() or not (gate / n).is_file()
                  or (primary / n).read_bytes() != (gate / n).read_bytes()]
    only_primary, only_gate = sorted(set(a) - set(b)), sorted(set(b) - set(a))
    return {"passed": bool(a) and not (differ or csv_differ or only_primary or only_gate), "compared": len(a),
            "differ": differ, "csv_differ": csv_differ, "only_in_primary": only_primary, "only_in_gate": only_gate}


def level_name(entry: Mapping) -> str:
    """The output directory of one derived level, `<check>.<key>=<value>` (sensitivity.derived_file_name less .json)."""
    from eval_v4.sensitivity import derived_file_name
    return derived_file_name(entry["key_path"], entry["value"])[: -len(".json")]


def registered_level_names() -> list[str]:
    """The 18 level names of section 3 (sensitivity.non_registered), in table order."""
    from eval_v4.sensitivity import non_registered
    return [level_name({"key_path": s.key_path, "value": v}) for s, v in non_registered()]


def derived_levels(base: Path, derived_dir: Path | None, work_dir: Path, *,
                   expected_base_sha256: str | None) -> tuple[Path, dict]:
    """The 18 derived files and their manifest: the given directory, or work_dir/thresholds (generated from the base on
    first use, sensitivity.generate_sensitivity_set). Every file's sha256 is checked against the manifest, and the
    manifest's (key_path, value) set must be exactly section 3's 18 non-registered settings."""
    from eval_v4.sensitivity import MANIFEST_NAME as THRESHOLDS_MANIFEST, generate_sensitivity_set, non_registered
    if derived_dir is None:
        derived_dir = work_dir / THRESHOLDS_DIR
        if not (derived_dir / THRESHOLDS_MANIFEST).is_file():
            generate_sensitivity_set(base, derived_dir, expected_base_sha256=expected_base_sha256)
    manifest = _read_strict(derived_dir / THRESHOLDS_MANIFEST, "the sensitivity thresholds manifest")
    files = manifest.get("files") or []
    wanted = {(s.key_path, float(v)) for s, v in non_registered()}
    try:
        got = [(e["key_path"], float(e["value"])) for e in files]
    except (KeyError, TypeError, ValueError) as exc:
        raise RunnerError(f"{derived_dir}: malformed manifest entry: {exc}") from exc
    if len(got) != len(set(got)) or set(got) != wanted:
        raise RunnerError(f"{derived_dir}: the manifest's settings are not the 18 non-registered settings of "
                          f"WP2-sensitivity-v1 section 3 (missing {sorted(wanted - set(got))}, extra "
                          f"{sorted(set(got) - wanted)})")
    base_sha = load_thresholds(base, expected_sha256=expected_base_sha256)["_sha256"]
    for entry in files:
        if _sha(derived_dir / entry["file"]) != entry["sha256"]:
            raise RunnerError(f"{derived_dir / entry['file']}: sha256 differs from its manifest")
        if level_name(entry) + ".json" != entry["file"]:
            raise RunnerError(f"{entry['file']}: not the file name of {entry['key_path']}={entry['value']}")
        if entry.get("base_sha256") != base_sha:
            raise RunnerError(f"{entry['file']}: derived from {entry.get('base_sha256')}, not the base {base_sha}")
    return derived_dir, manifest


def _next_invocation(work: Path) -> int:
    gates = work / GATE_DIR
    used = [int(p.name) for p in gates.iterdir() if p.name.isdigit()] if gates.is_dir() else []
    used += [int(p.name.split(".")[1]) for p in work.glob("sensitivity_manifest.*.json") if p.name.split(".")[1].isdigit()]
    return max(used, default=0) + 1


def sensitivity_run(items: Sequence[Item], *, primary: Path | str, out: Path | str, run_set: str,
                    base: Path | str, derived: Path | str | None = None,
                    gate_only: bool = False, levels: Iterable[str] | None = None,
                    expected_base_sha256: str | None = REGISTERED_THRESHOLDS_SHA256, sheets_dir: Path | str | None = None,
                    log: Callable[[str], None] | None = None, unscored: Sequence[Mapping] = ()) -> dict:
    """Section 4 (see the block comment above): this invocation's gate first, then, unless `gate_only`, each derived
    level not yet run (or only `levels`, by directory name) into out/<run set>/<check>.<key>=<value>/. GateFailed when
    the gate fails (no level runs). Returns this invocation's manifest (also written as sensitivity_manifest.<n>.json)."""
    primary, base = Path(primary), Path(base)
    work = Path(out) / run_set
    names = registered_level_names()
    wanted = None if levels is None else list(levels)
    if wanted is not None and set(wanted) - set(names):
        raise RunnerError(f"unknown level(s): {', '.join(sorted(set(wanted) - set(names)))}")
    todo = [] if gate_only else [n for n in names if wanted is None or n in wanted]
    existing = [n for n in todo if (work / n).exists()]
    if existing:
        raise RunnerError(f"refusing to overwrite: level director{'ies' if len(existing) > 1 else 'y'} "
                          f"{', '.join(existing)} already in {work}")
    work.mkdir(parents=True, exist_ok=True)
    n = _next_invocation(work)
    gate_inputs = load_inputs(base, sensitivity=True, base_path=base, expected_sha256=expected_base_sha256,
                              expected_base_sha256=expected_base_sha256, sheets_dir=sheets_dir)
    if DERIVED_KEY in gate_inputs.thresholds:
        raise RunnerError(f"{base}: the base is itself a derived file")
    gate_dir = work / GATE_DIR / str(n)
    run(items, gate_inputs, gate_dir, run_set=run_set, devset=False, log=log, unscored=unscored)
    gate = compare_outputs(primary, gate_dir)
    gate.update({"invocation": n, "primary": str(primary), "gate": str(gate_dir), "base": str(base),
                 "base_sha256": gate_inputs.thresholds["_sha256"], "rule": "WP2-sensitivity-v1 §4.4"})
    _write_json(work / gate_report_name(n), gate)
    manifest = {"schema": SENSITIVITY_MANIFEST_SCHEMA, "invocation": n, "eval_v4_version": __version__,
                "eval_v4_source_sha256": source_sha256(), "run_set": run_set,
                "runs": len({i.entry.run_id for i in items}), "results": len(items), "primary": str(primary),
                "base": {"file": str(base), "sha256": gate_inputs.thresholds["_sha256"]},
                "gate_only": gate_only, "requested_levels": todo,
                "regression_gate": {k: gate[k] for k in ("passed", "compared", "differ", "csv_differ",
                                                          "only_in_primary", "only_in_gate")},
                "levels": []}
    if not gate["passed"]:
        _write_json(work / manifest_name(n), manifest)
        raise GateFailed(f"regression gate failed ({work / gate_report_name(n)}): stop and report to the PM "
                         f"(WP2-sensitivity-v1 §4.4; no code or threshold is changed)")
    if todo:
        derived_dir, thresholds_manifest = derived_levels(base, None if derived is None else Path(derived), work,
                                                          expected_base_sha256=expected_base_sha256)
        manifest["thresholds_manifest"] = {"dir": str(derived_dir), "sha256": _sha(derived_dir / "manifest.json")}
        by_name = {level_name(e): e for e in thresholds_manifest["files"]}
        for name in todo:
            entry = by_name[name]
            inputs = load_inputs(derived_dir / entry["file"], sensitivity=True, base_path=base,
                                 expected_sha256=entry["sha256"], expected_base_sha256=expected_base_sha256,
                                 sheets_dir=sheets_dir)
            level_manifest = run(items, inputs, work / name, run_set=run_set, devset=False, log=log, unscored=unscored)
            manifest["levels"].append({"level": name, "check": entry["check"], "key_path": entry["key_path"],
                                       "value": entry["value"], "thresholds_sha256": entry["sha256"],
                                       "dir": str(work / name), "results": level_manifest["results"],
                                       "counts": level_manifest["counts"]})
    _write_json(work / manifest_name(n), manifest)
    return manifest


def _write_json(path: Path, data: Mapping) -> None:
    with path.open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")
