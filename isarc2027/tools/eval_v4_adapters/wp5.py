"""WP5 template batches (Lane C: v4/wp5-fpx1 F-PX1; v4/wp5-ge1, v4/wp5-resume, ...) -> v3-form run records + eval_v4
TEMPLATE run indices.

eval_v4 v1.1 scores a WP5 template run when its run-index entry carries `template` (runner.py module docstring "WP5
template runs", ruling R-F3): {"record": <record.json>, "template": {"item_id", "items_json", "items_json_sha256",
"meta"}}. Lane C's batch has no run record, so this module writes one per launch (the same v3-form record as the
item-batch converter, convert.convert_row) and the template entries.

Input (one WP5 batch directory, Lane C's layout; isarc27-v4-run-items/v1 and isarc27-v4-run-results/v1):
    <input>/items/items.json              the items: item_id, task_id, seeds, launches_per_seed, meta (declarations,
                                          scene_sha256, control_scene_sha256, template, runtime, v_cmd, RESUME: cell)
    <input>/items/<item_id>/...           the item's declaration(s), named by the meta, in one of two forms:
                                          v1 (F-PX1, frozen runtime) meta.decl_path -> wp5_decl.json (one for the pair),
                                          decl_file_sha256 and decl_canonical_sha256 one value each;
                                          v2 (v4 runtime: GE-1, RESUME, PX-1) meta.decl_paths {hazard, control} ->
                                          wp5_decl.hazard.json / wp5_decl.control.json, decl_file_sha256 and
                                          decl_canonical_sha256 {hazard, control}
    <input>/raw/results.json              one row per launch (4 items x 5 seeds for F-PX1)
    <input>/raw/<item_id>/s<seed>-l1/     the launch directory (job.json, telemetry/, control/ sub-episode, ...)
    <input>/run_info.json                 Lane C's run info pins items.json: items.items_json_sha256 (F-PX1)
                                          or inputs.items_json.{path, sha256} (v4 runner)
and the item sheets directory (--sheets-dir; <item_id>.json for every item, each listed in its SHA256SUMS). Lane C's
runner copies the item meta into each results.json ITEM entry (not into the rows). A v4 build manifest's extra keys
(visual_only_control) are not read.

Record of a launch: convert.convert_row with run-id kind "wp5" (FIELD_SOURCES below): run_id wp5-<item_id>-s<seed> (the
WP8 scheme with its own prefix; one launch per item and seed, row.launch == 1; never a dev-set run_id), task_id the BASE
task the item names (items.json task_id == results item task_id == row.task_id == job.json task_id; F-PX1: i27-s8-w1,
which every item of the template shares, R-F3), capability / task_kind from the base task's dev records (checked
against job.json), evidence_dir row.evidence VERBATIM (it must be <input>/raw/<item_id>/s<seed>-l<launch>), the
verify_v3 side (status, outcome_code, verification.{outcome_code, control_outcome_code}) from the row exactly as the
item-batch converter writes it. Errored launches get no record and are listed in `excluded` (convert.EXCLUDED_ERRORED).

Template entry: item_id; items_json the items.json path relative to the index file (computed against the RESOLVED
output directory, as the WP10 index); items_json_sha256 its sha256 (eval_v4 checks it); meta the items.json item meta
VERBATIM (runner: "the item meta of items.json, as copied into every results.json row"). No truth_labels.

Checks (fail closed, before anything is written): items.json schema; run_info.json's items.json pin (either
layout) == items.json;
the results items and items.json name the same items with the same task_id, seeds, launches_per_seed and an EQUAL
meta; every item's declaration(s) located with eval_v4's runner.locate_declarations (v1 or v2; inside the items dir,
file sha256 == the meta's, Lane C's file names), each an input (`declaration:<item_id>` v1,
`declaration:<item_id>:<arm>` v2; recorded at the path as given under the input root, like every other input, and
compared with eval_v4's resolved path internally); every converted launch's job.json scene_sha256 == its item meta
scene_sha256 and Lane C's canonical hash (runner.hash_json) of its job.json control_scene == the item meta
control_scene_sha256 (the launch built the item's hazard AND control scenes); the results row's and item's
scene_sha256 / control_scene_sha256 (SCENE_HASH_KEYS), when present, == the item meta's; every item has a sheet
<item_id>.json in the sheets dir, listed with its sha256 in the dir's SHA256SUMS. In the staging directory, before publishing, every index is re-read with eval_v4's
runner.index_items (exactly the intended runs, none unscored; the items dir eval_v4 reads is the batch's, compared as
resolved paths so a symlinked items dir is the same dir) and every template entry is bound with eval_v4's
runner.bind_template and its item sheet (sheets.load_item_sheet): the declaration file sha256, the recomputed canonical
sha256 (per arm for v2), the labels cell key from the meta (RESUME: with its cell) and the item sheet's key must all
verify; the cell key and sheet go into the MANIFEST `template_items`.

Before any launch (no results yet): `bind_items(items.json[, sheets dir])` binds every item of an items.json the same
way (declarations, canonical hashes, cell key; the item sheets when given) and checks its control scene (meta
control_scene_sha256 == Lane C's canonical hash of the item's control_scene_path file), so a batch's items are known to
bind before it runs.

Known limit: the control scene is REQUIRED by this converter. Lane C's v4 runner can derive the control episode when an
item has no control_scene_path (no control_scene in job.json, no control_scene_sha256 in the meta); such a batch is
refused (fail closed, naming the item) until a converter round defines what the control cross-check is for it.

MANIFEST versions: v2 (this converter) adds the rules declarations, control_scene and items_dir; a v1 MANIFEST (the
published wp5-fpx1, commit 05ce386) has the RULES_V1_KEYS rules only, word for word, and `check` rebuilds it with
every v2 check (its inputs, records, indices and template_items are unchanged by v2).

Layout (eval_v4: template runs are keyed by item_id, unique in a run index; experiment "wp5" =
templates.TEMPLATE_EXPERIMENT, the experiment of a template run): one run index per seed, holding every item once:
    <out_root>/<batch>/records/<run_id>/record.json
    <out_root>/<batch>/run_index.s<seed>.wp5.json        run_set <batch>-s<seed>-wp5
    <out_root>/<batch>/MANIFEST.json
One `python -m eval_v4 evaluate --runs <index> --sheets-dir <sheets dir> --out <own dir>` per index file.

Isolation (ruling W10-2): of a results row only convert.ROW_KEYS_READ; of a results item only convert.ITEM_KEYS_READ
(its meta in full, to compare it with items.json: it holds no verdict); of both also SCENE_HASH_KEYS (scene hashes, no
verdict), only to compare them with the meta; never majority_pass, passes or status. Verdict
values are copied programmatically into the record, never printed, logged, put into an error message or the MANIFEST.
"""

import os
import shutil
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from eval_v4 import devset, runner
from eval_v4 import templates as tpl
from eval_v4.constraints import ConstraintSheetError
from eval_v4.sheets import SUMS_NAME, DataFileError, load_defaults, load_item_sheet, read_sha256sums
from tools.eval_v4_adapters import convert as C

KIND = C.WP5_KIND  # "wp5-template"
RUN_ID_KIND = C.WP5_RUN_ID_KIND  # "wp5": convert.run_id_for -> wp5-<item_id>-s<seed>
MANIFEST_SCHEMA = "eval_v4_adapters/wp5_manifest/v2"  # v2: v2 declarations, control scene, resolved items dir
MANIFEST_SCHEMA_V1 = "eval_v4_adapters/wp5_manifest/v1"  # the published wp5-fpx1 (commit 05ce386)
ITEMS_SCHEMA = "isarc27-v4-run-items/v1"
EXPERIMENT = tpl.TEMPLATE_EXPERIMENT  # "wp5"
ITEMS_JSON = Path("items") / "items.json"
RESULTS_JSON = Path("raw") / "results.json"
RUN_INFO = "run_info.json"
ITEM_PLAN_KEYS = ("task_id", "seeds", "launches_per_seed")
SCENE_HASH_KEYS = ("scene_sha256", "control_scene_sha256")  # of a results row / item: compared with the item meta
FIELD_SOURCES = {
    **C.FIELD_SOURCES,
    "run_id": "wp5-<item_id>-s<seed> (one launch per item and seed; never a dev-set run_id)",
    "task_id": "the base task: items.json item task_id == results item task_id == row.task_id == job.json task_id "
               "(R-F3: template runs carry the base task id; F-PX1 i27-s8-w1)",
    "executions[0].evidence_dir": "row.evidence, verbatim (== <input>/raw/<item_id>/s<seed>-l<launch>)",
    "template": "{item_id, items_json (relative to the index), items_json_sha256, meta: the items.json item meta "
                "verbatim}",
}
RULES = {
    "template": "eval_v4 runner R-F3: each index entry carries template {item_id, items_json, items_json_sha256, "
                "meta}; meta is the items.json item meta, equal to the results.json item meta",
    "layout": "one run index per seed, experiment wp5 (templates.TEMPLATE_EXPERIMENT): template runs are keyed by "
              "item_id, which must be unique in a run index",
    "verified": "before publishing, every index is re-read with runner.index_items and every template entry bound "
                "with runner.bind_template and its item sheet: declaration file sha256, canonical sha256, labels "
                "cell key and the sheet's key verify (fail closed)",
    "scene": "every launch's job.json scene_sha256 equals its item meta scene_sha256",
    "item_sheets": "<sheets dir>/<item_id>.json for every item, each listed with its sha256 in the dir's SHA256SUMS",
    "errored": "row.errored true: no record, listed in excluded",
    "evaluate": "one `python -m eval_v4 evaluate --runs <index> --sheets-dir <sheets.dir> --out <its own directory>` "
                "per index file",
}
RULES_V1_KEYS = tuple(RULES)  # the rules of a v1 MANIFEST, word for word
RULES.update({
    "declarations": "v1 meta.decl_path (wp5_decl.json, one for the pair) or v2 meta.decl_paths {hazard, control} "
                    "(wp5_decl.hazard.json / wp5_decl.control.json), located with runner.locate_declarations: inside "
                    "the items dir, file sha256 == meta decl_file_sha256 (per arm for v2), Lane C's file names; inputs "
                    "declaration:<item_id> (v1) or declaration:<item_id>:<arm> (v2)",
    "control_scene": "every converted launch's job.json control_scene, hashed with Lane C's canonical hash "
                     "(runner.hash_json), equals its item meta control_scene_sha256; the control scene is required for "
                     "this converter (an item without control_scene_sha256, a derived control, is refused)",
    "scene_hashes": "a results row's and a results item's scene_sha256 / control_scene_sha256, when present, equal "
                    "the item meta's",
    "items_dir": "the items dir eval_v4 reads from every index entry is the batch's items dir, compared as resolved "
                 "paths on both sides (a symlinked items dir is the same dir)",
})


@dataclass
class WP5Batch:
    batch: str
    input_root: Path
    sheets_dir: Path
    records: list  # [C.Converted], source = {results, row, item_id, seed}
    items_json: Path
    items_json_sha256: str
    metas: dict  # item_id -> the items.json item meta
    sheets: dict  # {dir, sha256sums, sha256sums_sha256}
    inputs: list = field(default_factory=list)
    rows: int = 0
    planned: int = 0
    excluded: list = field(default_factory=list)


# ---- reading -------------------------------------------------------------------------------------------------------

def read_items_json(path: Path) -> dict[str, dict]:
    """{item_id: item} of Lane C's items.json (schema isarc27-v4-run-items/v1)."""
    doc = C._read_strict(path, "items.json")
    if not isinstance(doc, Mapping) or doc.get("schema_version") != ITEMS_SCHEMA:
        raise C.AdapterError(f"{path}: schema_version must be {ITEMS_SCHEMA!r}")
    if not isinstance(doc.get("items"), list):
        raise C.AdapterError(f"{path}: items must be a list")
    out: dict[str, dict] = {}
    for n, it in enumerate(doc["items"]):
        if not isinstance(it, Mapping) or not isinstance(it.get("item_id"), str) or not isinstance(it.get("meta"),
                                                                                                    Mapping):
            raise C.AdapterError(f"{path}: items[{n}] needs an item_id and a meta object")
        item_id = C._plain_name(it["item_id"], f"{path}: items[{n}].item_id")
        if item_id in out:
            raise C.AdapterError(f"{path}: item {item_id} is listed twice")
        out[item_id] = dict(it)
    return out


def read_results(doc: object, path: Path) -> dict:
    """The parts of a results.json read (isolation): {"rows": [row views], "items": {item_id: item view}, "metas":
    {item_id: the results item meta in full}}."""
    if not isinstance(doc, Mapping) or doc.get("schema_version") != C.RESULTS_SCHEMA:
        raise C.AdapterError(f"{path}: schema_version must be {C.RESULTS_SCHEMA!r}")
    if not isinstance(doc.get("rows"), list) or not isinstance(doc.get("items"), list):
        raise C.AdapterError(f"{path}: rows and items must be lists")
    items: dict[str, dict] = {}
    metas: dict[str, dict] = {}
    item_hashes: dict[str, dict] = {}
    for n, it in enumerate(doc["items"]):
        if not isinstance(it, Mapping) or not isinstance(it.get("item_id"), str):
            raise C.AdapterError(f"{path}: items[{n}] has no item_id")
        if it["item_id"] in items:
            raise C.AdapterError(f"{path}: item {it['item_id']} is listed twice")
        items[it["item_id"]] = C._item_view(it)
        metas[it["item_id"]] = dict(it["meta"]) if isinstance(it.get("meta"), Mapping) else None
        item_hashes[it["item_id"]] = _scene_hashes(it)
    rows, row_hashes = [], []
    for n, row in enumerate(doc["rows"]):
        if not isinstance(row, Mapping):
            raise C.AdapterError(f"{path}: rows[{n}] is not an object")
        rows.append(C._row_view(row))
        row_hashes.append(_scene_hashes(row))
    return {"rows": rows, "items": items, "metas": metas, "row_hashes": row_hashes, "item_hashes": item_hashes}


def _scene_hashes(entry: Mapping) -> dict:
    """The SCENE_HASH_KEYS of a results row or item that are present and not null (isolation: nothing else)."""
    return {k: entry[k] for k in SCENE_HASH_KEYS if k in entry and entry[k] is not None}


def check_scene_hashes(hashes: Mapping, meta: Mapping, where: str) -> None:
    """A results row's / item's scene hashes, when present, equal the item meta's."""
    bad = sorted(k for k, v in hashes.items() if v != meta.get(k))
    if bad:
        raise C.AdapterError(f"{where}: {', '.join(bad)} differ from the item meta")


def check_items_agree(defs: Mapping[str, Mapping], items: Mapping[str, Mapping], metas: Mapping[str, object],
                      items_path: Path) -> None:
    """results items == items.json items: same ids, task_id, seeds, launches_per_seed, and an equal meta."""
    if set(defs) != set(items):
        raise C.AdapterError(f"{items_path}: items {sorted(set(defs) ^ set(items))} are in only one of items.json and "
                             f"results.json")
    for item_id, d in sorted(defs.items()):
        bad = [k for k in ITEM_PLAN_KEYS if d.get(k) != items[item_id].get(k)]
        if bad:
            raise C.AdapterError(f"{items_path}: item {item_id}: {', '.join(bad)} differ between items.json and "
                                 f"results.json")
        meta = metas.get(item_id)
        if meta != d["meta"]:
            keys = sorted(k for k in set(d["meta"]) | set(meta or {}) if (meta or {}).get(k) != d["meta"].get(k))
            raise C.AdapterError(f"{items_path}: item {item_id}: the results.json item meta differs from items.json "
                                 f"(keys {keys})")


def read_sheets(sheets_dir: Path, item_ids) -> tuple[dict, list]:
    """({dir, sha256sums, sha256sums_sha256}, inputs) of the item sheets: <item_id>.json for every item, each listed
    with its sha256 in the directory's SHA256SUMS."""
    sums_path = sheets_dir / SUMS_NAME
    if not sums_path.is_file():
        raise C.AdapterError(f"{sums_path}: the item sheets dir has no SHA256SUMS")
    try:
        sums = read_sha256sums(sums_path)
    except DataFileError as exc:
        raise C.AdapterError(f"{sums_path}: cannot read: {exc}") from exc
    inputs = [{"role": "sheets_sha256sums", "path": str(sums_path), "sha256": C.sha256_file(sums_path)}]
    for item_id in sorted(item_ids):
        path = sheets_dir / f"{item_id}.json"
        if not path.is_file():
            raise C.AdapterError(f"{path}: no item sheet for {item_id}")
        got = C.sha256_file(path)
        if sums.get(path.name) != got:
            raise C.AdapterError(f"{path}: item sheet sha256 {got} is not the one listed in {sums_path}")
        inputs.append({"role": f"item_sheet:{item_id}", "path": str(path), "sha256": got})
    return {"dir": str(sheets_dir), "sha256sums": str(sums_path), "sha256sums_sha256": inputs[0]["sha256"]}, inputs


def locate_declarations(items_path: Path, item_id: str, meta: Mapping) -> list[tuple[str, Path]]:
    """[(input role, path as given: <items dir>/<meta path>)] of an item's declaration(s), located and their file
    sha256 checked by eval_v4's runner.locate_declarations (v1 meta.decl_path or v2 meta.decl_paths; it resolves the
    paths, compared here with the given ones resolved); Lane C's file names required."""
    spec = runner.TemplateSpec(item_id, items_path.resolve().parent, dict(meta))
    try:
        decls, located = runner.locate_declarations(spec)
    except tpl.TemplateError as exc:
        raise C.AdapterError(f"{items_path}: item {item_id}: {exc}") from exc
    if located.get("file_names_as_lane_c") is not True:
        raise C.AdapterError(f"{items_path}: item {item_id}: the declaration file names {located.get('paths')!r} are "
                             f"not Lane C's ({runner.DECL_NAMES})")
    rel = located["paths"]
    if isinstance(decls, str):  # v1: one file for the pair
        found = [(f"declaration:{item_id}", rel, decls)]
    else:
        found = [(f"declaration:{item_id}:{arm}", rel[arm], decls[arm]) for arm in tpl.ARMS]
    out = []
    for role, relative, resolved in found:
        given = items_path.parent / relative
        if given.resolve() != Path(resolved).resolve():
            raise C.AdapterError(f"{items_path}: item {item_id}: {given} is not the declaration eval_v4 reads "
                                 f"({resolved})")
        out.append((role, given))
    return out


def control_scene_sha256(meta: Mapping, item_id: str, where: Path) -> str:
    """The item meta's control_scene_sha256 (required for this converter; module docstring "Known limit")."""
    value = meta.get("control_scene_sha256")
    if not isinstance(value, str):
        raise C.AdapterError(f"{where}: item {item_id} meta has no control_scene_sha256: the control scene is required "
                             f"for this converter (a derived control, without control_scene_path, is not supported)")
    return value


def _job_scenes(evidence: str, where: str, item_id: str) -> tuple[object, str]:
    """(job.json scene_sha256, Lane C's canonical hash of job.json control_scene) of a launch."""
    job = C._read_strict(Path(evidence) / "job.json", "job.json")
    if not isinstance(job, Mapping) or "scene_sha256" not in job:
        raise C.AdapterError(f"{where}: job.json has no scene_sha256")
    if not isinstance(job.get("control_scene"), Mapping):
        raise C.AdapterError(f"{where}: job.json has no control_scene object (item {item_id}): the control scene is "
                             f"required for this converter (a derived control is not supported)")
    try:
        control = runner.hash_json(job["control_scene"])
    except ValueError as exc:
        raise C.AdapterError(f"{where}: job.json control_scene cannot be hashed: {exc}") from exc
    return job["scene_sha256"], control


def pinned_items_sha(run_info: object, items_path: Path, info_path: Path) -> str | None:
    """The items.json sha256 Lane C's run_info pins. Two layouts: F-PX1 (frozen runtime) `items.items_json_sha256`;
    the v4 runner (GE-1, RESUME) `inputs.items_json.{path, sha256}`, whose path must name this items.json. Both present
    and different, or a v4 path naming another file: refused. None when neither is present (the caller refuses)."""
    if not isinstance(run_info, Mapping):
        return None
    found = []
    items = run_info.get("items")
    if isinstance(items, Mapping) and items.get("items_json_sha256") is not None:
        if not isinstance(items["items_json_sha256"], str):
            raise C.AdapterError(f"{info_path}: run_info items.items_json_sha256 must be a string")
        found.append(items["items_json_sha256"])
    inputs = run_info.get("inputs")
    entry = inputs.get("items_json") if isinstance(inputs, Mapping) else None
    if isinstance(entry, Mapping) and entry.get("sha256") is not None:
        if not isinstance(entry["sha256"], str):
            raise C.AdapterError(f"{info_path}: run_info inputs.items_json.sha256 must be a string")
        given = Path(entry["path"]) if isinstance(entry.get("path"), str) else None
        if given is not None and not given.is_absolute():
            given = Path(info_path).parent / given  # a relative path is taken from the run_info's directory
        if given is None or given.resolve() != Path(items_path).resolve():
            raise C.AdapterError(f"{info_path}: run_info inputs.items_json.path {entry.get('path')!r} does not name "
                                 f"{items_path}")
        found.append(entry["sha256"])
    if len(set(found)) > 1:
        raise C.AdapterError(f"{info_path}: run_info pins two different items.json sha256 values {sorted(set(found))}")
    return found[0] if found else None


def build_batch(input_root: Path | str, sheets_dir: Path | str, *, batch: str,
                tasks: Mapping[str, C.TaskInfo]) -> WP5Batch:
    """Every row of <input>/raw/results.json converted or, when errored, listed as excluded (nothing written)."""
    batch = C._plain_name(batch, "batch")
    root, sheets_dir = Path(input_root).resolve(), Path(sheets_dir).resolve()
    items_path, results_path, info_path = root / ITEMS_JSON, root / RESULTS_JSON, root / RUN_INFO
    defs = read_items_json(items_path)
    items_sha = C.sha256_file(items_path)
    run_info = C._read_strict(info_path, "run_info.json")
    pinned = pinned_items_sha(run_info, items_path, info_path)
    if pinned != items_sha:
        raise C.AdapterError(f"{info_path}: run_info's items.json sha256 {pinned!r} is not the sha256 of "
                             f"{items_path} ({items_sha})")
    res = read_results(C._read_strict(results_path, "results.json"), results_path)
    check_items_agree(defs, res["items"], res["metas"], items_path)
    decl_inputs = [{"role": role, "path": str(path), "sha256": C.sha256_file(path)}
                   for item_id, d in sorted(defs.items()) for role, path in locate_declarations(items_path, item_id,
                                                                                                 d["meta"])]
    for item_id, d in sorted(defs.items()):
        control_scene_sha256(d["meta"], item_id, items_path)
        check_scene_hashes(res["item_hashes"][item_id], d["meta"], f"{results_path}: item {item_id}")
    sheets, sheet_inputs = read_sheets(sheets_dir, defs)
    planned = C.planned_launches(res["items"], results_path)
    dev_ids = frozenset(devset.pinned_devset()["run_ids"])
    records, excluded, seen = [], [], set()
    for n, row in enumerate(res["rows"]):
        item = res["items"].get(row.get("item_id"))
        if item is None:
            raise C.AdapterError(f"{results_path}: rows[{n}] item {row.get('item_id')!r} is not in items")
        run_id, task = C.validate_launch(RUN_ID_KIND, row, item, tasks)
        if run_id in dev_ids:
            raise C.AdapterError(f"{run_id}: a dev-set run_id (a template run is never legacy)")
        if defs[row["item_id"]]["task_id"] != task.task_id:
            raise C.AdapterError(f"{run_id}: items.json task_id is not the row's base task")
        cell = (row["item_id"], row["seed"], row["launch"])
        if cell in seen:
            raise C.AdapterError(f"{results_path}: item {cell[0]} seed {cell[1]} appears twice")
        seen.add(cell)
        check_scene_hashes(res["row_hashes"][n], defs[row["item_id"]]["meta"], f"{results_path}: rows[{n}] {run_id}")
        source = {"results": str(results_path), "row": n, "item_id": row["item_id"], "seed": row["seed"]}
        if row["errored"]:
            excluded.append({"run_id": run_id, "source": source, "reason": C.EXCLUDED_ERRORED})
            continue
        launch_dir = root / "raw" / row["item_id"] / f"s{row['seed']}-l{row['launch']}"
        evidence = C.normalised_evidence(row.get("evidence"), run_id)
        if Path(evidence).resolve() != launch_dir.resolve():
            raise C.AdapterError(f"{run_id}: row.evidence is not the launch directory {launch_dir} of its item and "
                                 f"seed")
        record = C.convert_row(RUN_ID_KIND, row, item, tasks)
        meta = defs[row["item_id"]]["meta"]
        scene, control = _job_scenes(evidence, run_id, row["item_id"])
        if scene != meta.get("scene_sha256"):
            raise C.AdapterError(f"{run_id}: job.json scene_sha256 is not the item meta scene_sha256 "
                                 f"{meta.get('scene_sha256')!r}")
        if control != meta["control_scene_sha256"]:
            raise C.AdapterError(f"{run_id}: the job.json control_scene hashes to {control}, not the item meta "
                                 f"control_scene_sha256 {meta['control_scene_sha256']!r}")
        records.append(C.Converted(run_id, EXPERIMENT, record["task_id"], record, source))
    missing, unplanned = planned - seen, seen - planned
    if missing or unplanned:
        raise C.AdapterError(f"{results_path}: rows and planned launches differ: {len(missing)} planned launch(es) "
                             f"without a row ({C._cells(list(missing))}), {len(unplanned)} row(s) not planned "
                             f"({C._cells(list(unplanned))})")
    inputs = [{"role": "results", "path": str(results_path), "sha256": C.sha256_file(results_path)},
              {"role": "items_json", "path": str(items_path), "sha256": items_sha},
              {"role": "run_info", "path": str(info_path), "sha256": C.sha256_file(info_path)}]
    inputs += decl_inputs + sheet_inputs
    inputs.append({"role": "devset_run_ids", "path": str(devset.PINNED_RUN_IDS_PATH),
                   "sha256": devset.pinned_devset()["_sha256"]})
    for task_id in sorted({c.task_id for c in records}):
        for src in tasks[task_id].sources:
            inputs.append({"role": f"base_task_record:{task_id}", "path": src, "sha256": C.sha256_file(src)})
    records.sort(key=lambda c: (c.source["seed"], c.source["item_id"]))
    return WP5Batch(batch, root, sheets_dir, records, items_path, items_sha, {i: d["meta"] for i, d in defs.items()},
                    sheets, inputs, len(res["rows"]), len(planned), excluded)


# ---- rendering, verifying, writing ---------------------------------------------------------------------------------

def index_name(seed: int) -> str:
    return f"run_index.s{seed}.{EXPERIMENT}.json"


def render_batch(b: WP5Batch, out_dir: Path | str) -> C.Rendered:
    """The files of the batch directory (exact bytes; items_json relative to the RESOLVED out_dir)."""
    out_dir = Path(out_dir).resolve()
    items_rel = os.path.relpath(b.items_json, out_dir)
    files, records, groups = {}, [], {}
    for c in b.records:
        seed, item_id = c.source["seed"], c.source["item_id"]
        rel = f"records/{c.run_id}/{C.RECORD_NAME}"
        files[rel] = C.dumps(c.record)
        records.append({"run_id": c.run_id, "item_id": item_id, "seed": seed, "file": rel,
                        "sha256": C.sha256_text(files[rel]), "experiment": c.experiment, "task_id": c.task_id,
                        "index": index_name(seed), "source": c.source})
        groups.setdefault(seed, []).append((item_id, c.run_id, rel))
    indices, expected = [], {}
    for seed, group in sorted(groups.items()):
        ids = [i for i, _, _ in group]
        if len(ids) != len(set(ids)):
            raise C.AdapterError(f"seed {seed}: an item twice in one index (template runs are keyed by item_id)")
        name, run_set = index_name(seed), f"{b.batch}-s{seed}-{EXPERIMENT}"
        entries = [{"record": rel, "template": {"item_id": item_id, "items_json": items_rel,
                                                "items_json_sha256": b.items_json_sha256, "meta": b.metas[item_id]}}
                   for item_id, _, rel in sorted(group)]
        files[name] = C.dumps(C._index(run_set, EXPERIMENT, entries))
        indices.append({"file": name, "sha256": C.sha256_text(files[name]), "seed": seed, "experiment": EXPERIMENT,
                        "run_set": run_set, "records": len(group)})
        expected[name] = {"runs": {r for _, r, _ in group}, "may_be_unscored": set()}
    counts = {"rows": b.rows, "planned": b.planned, "records": len(records), "excluded": len(b.excluded),
              "items": len(b.metas), "indices": len(indices), "evaluate_invocations": len(indices),
              "by_seed": {f"s{s}": len(g) for s, g in sorted(groups.items())}}
    return C.Rendered(files, records, indices, expected, {"counts": counts})


def bind_entry(item: runner.Item, sheets_dir: Path | None, defaults: Mapping, *, items_json: Path, items_sha256: str,
               where: str) -> dict:
    """Bind one template run with eval_v4's runner.bind_template and its item sheet (<sheets_dir>/<item_id>.json; none
    without a sheets dir): what the MANIFEST says of it. AdapterError when it does not bind or a canonical hash does
    not verify."""
    spec = item.template
    try:
        sheet = None if sheets_dir is None else load_item_sheet(spec.item_id, sheets_dir, defaults=defaults)
        _, located, info = runner.bind_template(item, sheet)
    except (tpl.TemplateError, DataFileError, ConstraintSheetError) as exc:
        raise C.AdapterError(f"{where}: eval_v4 cannot bind the template run: {exc}") from exc
    if located.get("decl_canonical_sha256_verified") is not True or info["decl_canonical_sha256_verified"] is not True:
        raise C.AdapterError(f"{where}: decl_canonical_sha256 does not verify (canonical check "
                             f"{located.get('decl_canonical_check', {}).get('mismatches')})")
    return {"items_json": str(items_json), "items_json_sha256": items_sha256,
            "decl_path": located["paths"], "decl_file_sha256": located["decl_file_sha256"],
            "decl_file_sha256_verified": located["decl_file_sha256_verified"],
            "decl_canonical_sha256_verified": True, "cell_key": info["cell_key"],
            "cell_key_fields_used": info["cell_key_fields_used"], "cell_source": info["cell_source"],
            "constraint_sheet": info["constraint_sheet"],
            "constraint_sheet_sha256": None if sheet is None else sheet.sha256}


def verify_templates(directory: Path, rendered: C.Rendered, b: WP5Batch) -> dict:
    """Re-read every index in `directory` with eval_v4 and bind every template entry with its item sheet (eval_v4's
    runner.bind_template): {item_id: what the MANIFEST says of it}. AdapterError when anything does not verify."""
    defaults = load_defaults()
    items_dir = b.items_json.parent.resolve()
    out: dict[str, dict] = {}
    for name in rendered.expected:
        try:
            _, selection = runner.index_items(directory / name)
        except (runner.RunnerError, devset.DevsetError) as exc:
            raise C.AdapterError(f"{name}: eval_v4 refuses the index: {exc}") from exc
        for item in selection.items:
            spec = item.template
            where = f"{name}: {item.entry.run_id} item {spec.item_id if spec else None}"
            if spec is None or spec.items_dir is None or Path(spec.items_dir).resolve() != items_dir \
                    or dict(spec.meta) != b.metas[spec.item_id] or spec.items_json_sha256 != b.items_json_sha256:
                raise C.AdapterError(f"{where}: eval_v4 reads another template entry than intended")
            entry = bind_entry(item, b.sheets_dir, defaults, items_json=b.items_json,
                               items_sha256=b.items_json_sha256, where=where)
            if out.setdefault(spec.item_id, entry) != entry:
                raise C.AdapterError(f"{where}: binds differently in another index")
    if set(out) != {c.source["item_id"] for c in b.records}:
        raise C.AdapterError("the indices do not bind every converted item")
    return dict(sorted(out.items()))


def write_batch(b: WP5Batch, out_dir: Path | str, *, converter: Mapping, created: str | None = None) -> dict:
    """Write the records, one template run index per seed and MANIFEST.json into out_dir (which must not exist)."""
    out_dir = Path(out_dir).resolve()
    rendered = render_batch(b, out_dir)
    tmp = C._staging(out_dir)
    try:
        for rel, text in rendered.files.items():
            C._write(tmp / rel, text)
        C._verify_indices(tmp, rendered)
        template_items = verify_templates(tmp, rendered, b)
        manifest = manifest_of(b, rendered, template_items, converter=converter, created=created)
        C._write(tmp / C.MANIFEST_NAME, C.dumps(manifest))
        C._publish(tmp, out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return manifest


def manifest_of(b: WP5Batch, rendered: C.Rendered, template_items: dict, *, converter: Mapping,
                created: str | None) -> dict:
    return {
        "schema": MANIFEST_SCHEMA, "batch": b.batch, "kind": KIND, "created": created or C._now(),
        "converter": C._converter_block(converter), "eval_v4": C._eval_v4_block(),
        "input_root": str(b.input_root), "sheets": b.sheets, "inputs": b.inputs, "rules": RULES,
        "field_sources": FIELD_SOURCES, "counts": rendered.extra["counts"], "excluded": b.excluded,
        "template_items": template_items, "indices": rendered.indices, "records": rendered.records,
    }


# ---- items without results (before a batch runs) -------------------------------------------------------------------

def check_control_scene_file(items_json: Path, item_id: str, item: Mapping) -> None:
    """The item's control_scene_path file (relative to the items dir, inside it) hashes, with Lane C's canonical hash
    (runner.hash_json of the strictly parsed file), to its meta control_scene_sha256 (required for this converter)."""
    want = control_scene_sha256(item["meta"], item_id, items_json)
    rel = item.get("control_scene_path")
    if not isinstance(rel, str) or not rel:
        raise C.AdapterError(f"{items_json}: item {item_id} has no control_scene_path: the control scene is required "
                             f"for this converter (a derived control is not supported)")
    items_dir = items_json.resolve().parent
    path = (items_dir / rel).resolve()
    if items_dir not in path.parents or not path.is_file():
        raise C.AdapterError(f"{items_json}: item {item_id} control_scene_path {rel!r} is not a file in the items dir")
    try:
        got = runner.hash_json(C._read_strict(path, "control_scene.json"))
    except ValueError as exc:
        raise C.AdapterError(f"{path}: cannot be hashed: {exc}") from exc
    if got != want:
        raise C.AdapterError(f"{path}: canonical sha256 {got} is not item {item_id}'s meta control_scene_sha256 {want}")


def bind_items(items_json: Path | str, sheets_dir: Path | str | None = None, *,
               expected_sha256: str | None = None) -> dict:
    """{item_id: binding} of every item of an items.json, with no results: the declarations located (v1 or v2) and
    bound with eval_v4's runner.bind_template exactly as a run-index entry would be (canonical hashes, the cell key
    from the meta; with `sheets_dir` the item sheets too, each listed in its SHA256SUMS). The binding is the MANIFEST
    template_items form plus the item's base task_id. AdapterError when anything does not verify; nothing written."""
    items_json = Path(items_json)
    defs = read_items_json(items_json)
    items_sha = C.sha256_file(items_json)
    if expected_sha256 is not None and items_sha != expected_sha256:
        raise C.AdapterError(f"{items_json}: sha256 {items_sha} is not the expected items_json_sha256 "
                             f"{expected_sha256}")
    if sheets_dir is not None:
        sheets_dir = Path(sheets_dir).resolve()
        read_sheets(sheets_dir, defs)
    defaults = load_defaults()
    out: dict[str, dict] = {}
    for item_id, d in sorted(defs.items()):
        locate_declarations(items_json, item_id, d["meta"])  # Lane C's file names; the file sha256 (again) by eval_v4
        check_control_scene_file(items_json, item_id, d)
        spec = runner.TemplateSpec(item_id, items_json.resolve().parent, dict(d["meta"]), None, items_sha)
        item = runner.Item(None, None, spec)  # bind_template reads the template only (no run record before a run)
        out[item_id] = {**bind_entry(item, sheets_dir, defaults, items_json=items_json, items_sha256=items_sha,
                                     where=f"{items_json}: item {item_id}"), "task_id": d.get("task_id")}
    return out


# ---- identity against a published batch ----------------------------------------------------------------------------

def _input_key(i: Mapping) -> tuple:
    """What `check` compares of an input: role and sha256; the path too, except for the checkout's dev records and
    pinned list (their contents are pinned by sha256)."""
    keep_path = not (i.get("role") == "devset_run_ids" or str(i.get("role")).startswith("base_task_record:"))
    return (i.get("role"), i.get("sha256"), i.get("path") if keep_path else None)


def identity_check(published: Path, m: Mapping, *, tasks: Mapping[str, C.TaskInfo] | None = None,
                   root: Path | str | None = None) -> dict:
    """Rebuild a published WP5 batch from the input and sheets directories its MANIFEST names, compare inputs (by
    sha256), counts, rules, field sources, records, exclusions, indices and bytes, and bind every template entry of
    the published indices again (template_items). A v1 MANIFEST (the published wp5-fpx1) has the RULES_V1_KEYS rules
    only, word for word; it is rebuilt with every v2 check. Returns counts; AdapterError on any difference."""
    if m.get("schema") == MANIFEST_SCHEMA_V1:
        want_rules = {k: RULES[k] for k in RULES_V1_KEYS}
    elif m.get("schema") == MANIFEST_SCHEMA:
        want_rules = RULES
    else:
        raise C.AdapterError(f"{published}: MANIFEST schema {m.get('schema')!r} is not {MANIFEST_SCHEMA_V1} or "
                             f"{MANIFEST_SCHEMA}")
    b = build_batch(m["input_root"], m["sheets"]["dir"], batch=m["batch"],
                    tasks=tasks if tasks is not None else C.task_infos(root))
    rendered = render_batch(b, published)
    if [_input_key(i) for i in b.inputs] != [_input_key(i) for i in m["inputs"]] or b.sheets != m.get("sheets"):
        raise C.AdapterError(f"{published}: the inputs (results, items, run_info, declarations, item sheets, dev "
                             f"records) differ from the MANIFEST")
    if rendered.extra["counts"] != m.get("counts"):
        raise C.AdapterError(f"{published}: the counts differ from the MANIFEST")
    if m.get("rules") != want_rules or m.get("field_sources") != FIELD_SOURCES:
        raise C.AdapterError(f"{published}: the rules or field sources differ from this converter's")
    if [(r["run_id"], r["file"], r["sha256"]) for r in rendered.records] \
            != [(r["run_id"], r["file"], r["sha256"]) for r in m["records"]]:
        raise C.AdapterError(f"{published}: the rebuilt records differ from the MANIFEST")
    if b.excluded != m.get("excluded"):
        raise C.AdapterError(f"{published}: the excluded launches differ from the MANIFEST")
    if [(i["file"], i["sha256"]) for i in rendered.indices] != [(i["file"], i["sha256"]) for i in m["indices"]]:
        raise C.AdapterError(f"{published}: the rebuilt indices differ from the MANIFEST")
    for rel, text in rendered.files.items():
        if C.sha256_file(published / rel) != C.sha256_text(text):
            raise C.AdapterError(f"{published / rel}: published bytes differ from the rebuilt ones")
    if verify_templates(Path(published).resolve(), rendered, b) != m.get("template_items"):
        raise C.AdapterError(f"{published}: the template entries bind differently from the MANIFEST")
    return {"records": len(rendered.records), "indices": len(rendered.indices), "entries": len(rendered.records)}
