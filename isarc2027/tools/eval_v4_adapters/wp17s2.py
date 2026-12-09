"""WP17 s2 (Lane C's 21 runs: task ids i27-s2-w4 ... i27-s2-w10 x seeds 11, 22, 33; PM R308, 2026-11-18) -> eval_v4
run indices, through the WP6 converter (tools/eval_v4_adapters/wp6.py) with its own `Flavor`.

Lane C ran these runs with the identical WP6 pipeline; its message on the export (relayed in Lane D's PLAN-wp17s2-v1)
gives the layout: the export `isarc27-v4-wp17s2-runs/v1` is the WP6 export `isarc27-v4-wp6-runs/v1` with exactly these
differences:
- top level: `schema_version` is EXPORT_SCHEMA; the other top-level keys are WP6's (branch, counts, eval_v4, exporter,
  head, models_lock_sha256, notes, old_record_source (null), physics_lock, registration, rows, runtime_lock_sha256,
  unity_project_clean), the header copied verbatim into the MANIFEST as for WP6; branch, head, runtime_lock_sha256,
  models_lock_sha256 and unity_project_clean are objects with the single key `site` (of head only head["site"] is read,
  for a hook run, as wp6.py reads head[<row.experiment>]);
- every row: `batch` is ROW_BATCH ("wp17-s2", with a hyphen: Lane C's correction after A's decision); `experiment`
  site; `task_id` one of TASK_IDS; `cell` family/Wk/seed (e.g. s2/W4/11), `wording_unit` s2/Wk, `family` s2; the 30
  row keys of WP6, with `old_run_id`, `old_supersedes` and `old_record_sha256` null;
- unchanged: the evidence-launch marker (isarc27-wp6-evidence-launch/v1), the hook sidecar
  (isarc27-wp6-feasibility-hook/v1) and the run layout <raw>/runs/<run_id>/record.json and evidence/, a hook run's
  evidence launch in evidence/evidence-launch/.
So every rule of wp6.py holds here unchanged (rows and attempts, normal and hook runs, a run with no evidence launch,
disjointness, the dev-set run_ids, the re-read of every index with eval_v4, the output layout and `identity_check`);
only the Flavor below differs: export schema, row batch, MANIFEST kind (convert.WP17S2_KIND) and schema, the default
batch name, the task infos, the rules / field sources (one more entry each) and the MANIFEST counts.by_kind (below).

Base-task rule (PM R308): the WP17 s2 task ids have no dev records, so convert.task_infos knows none of them. A row's
task info is read from the dev records of the base task BASE_TASK (convert.task_infos): its capability and experiment,
with `task_id` the row's own and `task_kind` W4 ... W10 from the task_id's suffix (-w4 -> W4). A task_id outside
TASK_IDS is refused (a WP6 row, or any other, is refused here; a row of this export is refused by the WP6 path through
its batch and the export's schema). As in WP6, the task info gives the experiment the row must have; capability and
task_kind are carried, not compared (wp6.py compares the record's capability with the job.json's and the sidecar's,
not with the task info). The MANIFEST records the mapping in its inputs: one input per source dev record of BASE_TASK
and per task_id seen, role `base_task_record:<task_id><-<BASE_TASK>` (the `base_task_record:` prefix: `check` compares
these by role and sha256, not by path, as for every converted batch).

Counts by kind (PM R315): the MANIFEST `counts` has one more key than WP6's, `by_kind`, taken only from the export's
counted rows as this converter has checked them (never from attempts.jsonl or any other file):
    evidence       hook rows with their evidence launch (index runs, synthesized record)
    no_evidence    hook rows with no evidence launch (excluded `no_evidence_launch`, as in WP6; in no index)
    model_refusal  counted normal rows with row.result_code == "MODEL_REFUSAL" and no scored execution (index runs,
                   selected_execution null, eval_v4 lists them as unscored); a MODEL_REFUSAL row with a scored
                   execution is refused, not counted (PM R315 defines the kind as both)
    other_normal   the remaining counted normal rows
The four must sum to the counted rows, else the batch is refused (fail closed). result_code is compared, never printed;
only these counts enter the MANIFEST. Nothing makes a no_evidence row scorable (no id mapping, no scene rebuild).

Two eval_v4 blocks (PM, 2026-11-19): the export's top-level `eval_v4` (copied verbatim into MANIFEST `header.eval_v4`)
is the eval_v4 pin at run time (v1.2 for s2), not the scoring version; MANIFEST `eval_v4` (version, source_sha256) is
the scorer of the converting checkout. header.eval_v4 is never read: nothing compares it with the scorer or refuses on
it (`check` compares the header only with the export it was copied from, as every other header key).
"""

from collections.abc import Mapping, Sequence
from pathlib import Path

from tools.eval_v4_adapters import convert as C
from tools.eval_v4_adapters import wp6 as W6

KIND = C.WP17S2_KIND  # "wp17s2"
MANIFEST_SCHEMA = "eval_v4_adapters/wp17s2_manifest/v1"
DEFAULT_BATCH = "wp17s2"
EXPORT_SCHEMA = "isarc27-v4-wp17s2-runs/v1"
ROW_BATCH = "wp17-s2"  # with a hyphen (Lane C's correction after A's decision); KIND and the batch name: wp17s2
BASE_TASK = "i27-s2-w1"  # PM R308: the s2 task whose dev records give capability and experiment
TASK_IDS = tuple(f"i27-s2-w{k}" for k in range(4, 11))  # i27-s2-w4 ... i27-s2-w10
MODEL_REFUSAL = "MODEL_REFUSAL"  # PM R315: counted normal rows with this result_code are counted apart (by_kind)


def task_kind_of(task_id: str) -> str:
    """W4 ... W10 from the suffix of a task_id in TASK_IDS (i27-s2-w4 -> W4)."""
    return "W" + task_id.rsplit("-w", 1)[1]


def task_info(tasks: Mapping[str, C.TaskInfo], task_id: str) -> C.TaskInfo | None:
    """The base-task rule (module docstring): None for a task_id outside TASK_IDS; AdapterError when the dev records
    have no BASE_TASK."""
    if task_id not in TASK_IDS:
        return None
    base = tasks.get(BASE_TASK)
    if base is None:
        raise C.AdapterError(f"the base task {BASE_TASK} has no dev record: no capability / experiment for {task_id}")
    return C.TaskInfo(task_id, base.capability, task_kind_of(task_id), base.experiment, base.sources)


def kind_counts(runs: Sequence[W6.Run], counted: Mapping[int, Mapping]) -> dict:
    """counts.by_kind (module docstring, PM R315) of the checked counted runs and the views of the counted rows,
    {row index: row}; AdapterError when the four do not sum to the counted rows."""
    kinds = {r.row_index: r.kind for r in runs}
    if set(kinds) != set(counted):
        raise C.AdapterError(f"by_kind: the checked runs {sorted(kinds)} are not the counted rows {sorted(counted)}")
    normal = [r for r in runs if r.kind == W6.NORMAL]
    refusals = [r for r in normal if counted[r.row_index]["result_code"] == MODEL_REFUSAL]
    scored = [f"rows[{r.row_index}] {r.run_id}" for r in refusals if not r.unscored]
    if scored:
        raise C.AdapterError(f"{', '.join(scored)}: counted as model_refusal (PM R315) but eval_v4 scores an execution "
                             f"of the record (a model refusal has none)")
    refusal = len(refusals)
    out = {"evidence": sum(k == W6.HOOK for k in kinds.values()),
           "no_evidence": sum(k == W6.NO_LAUNCH for k in kinds.values()),
           "model_refusal": refusal, "other_normal": len(normal) - refusal}
    if sum(out.values()) != len(counted):
        raise C.AdapterError(f"by_kind {out} does not sum to the {len(counted)} counted rows")
    return out


def base_role(task_id: str) -> str:
    """The MANIFEST input role of a BASE_TASK dev record read for task_id."""
    return f"base_task_record:{task_id}<-{BASE_TASK}"


RULES = {**W6.RULES,
         "task": f"task_id one of {', '.join(TASK_IDS)}; capability and experiment from the dev records of {BASE_TASK} "
                 f"(convert.task_infos), task_kind W4 ... W10 from the task_id (PM R308); inputs "
                 f"base_task_record:<task_id><-{BASE_TASK}"}
FIELD_SOURCES = {**W6.FIELD_SOURCES,
                 "task": f"the row's task_id; capability and experiment of the dev records of {BASE_TASK}; task_kind "
                         f"from the task_id suffix",
                 "counts.by_kind": "the export's counted rows as checked (PM R315): evidence = hook runs with an "
                                   "evidence launch, no_evidence = no_evidence_launch rows, model_refusal = normal "
                                   "runs with row.result_code MODEL_REFUSAL and no scored execution (one with a "
                                   "scored execution is refused), other_normal = the other normal runs; they sum to "
                                   "the counted rows",
                 "header.eval_v4": "the export's top-level eval_v4 verbatim: the eval_v4 pin at run time (v1.2 for "
                                   "s2), not the scoring version; never read, compared or refused on",
                 "eval_v4": "the scorer of the converting checkout (version, source_sha256)"}

FLAVOR = W6.Flavor(name="WP17 s2", kind=KIND, manifest_schema=MANIFEST_SCHEMA, default_batch=DEFAULT_BATCH,
                   export_schema=EXPORT_SCHEMA, row_batch=ROW_BATCH, task_info=task_info,
                   unknown_task=f"is not a WP17 s2 task id ({TASK_IDS[0]} ... {TASK_IDS[-1]}, PM R308)",
                   base_role=base_role, rules=RULES, field_sources=FIELD_SOURCES, kind_counts=kind_counts,
                   experiment_records=f"{BASE_TASK} (the base task, PM R308)")


def build_batch(export_path: Path | str, other_exports: Sequence[Path | str] = (), *, batch: str = DEFAULT_BATCH,
                tasks: Mapping[str, C.TaskInfo], root: Path | str | None = None) -> W6.WP6Batch:
    """wp6.build_batch with this flavor (the batch carries it, so wp6.write_batch writes this MANIFEST)."""
    return W6.build_batch(export_path, other_exports, batch=batch, tasks=tasks, root=root, flavor=FLAVOR)


def write_batch(b: W6.WP6Batch, out_dir: Path | str, *, converter: Mapping, created: str | None = None) -> dict:
    """wp6.write_batch of a batch built by build_batch above (refuses one of another flavor)."""
    if b.flavor is not FLAVOR:
        raise C.AdapterError(f"batch {b.batch} is a {b.flavor.name} batch, not a {FLAVOR.name} one")
    return W6.write_batch(b, out_dir, converter=converter, created=created)


def identity_check(published: Path, m: Mapping, *, tasks: Mapping[str, C.TaskInfo] | None = None,
                   root: Path | str | None = None) -> dict:
    """wp6.identity_check with this flavor (convert.identity_check dispatches a MANIFEST of kind KIND here)."""
    return W6.identity_check(published, m, tasks=tasks, root=root, flavor=FLAVOR)
