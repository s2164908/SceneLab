"""WP17 s2 (WP17-wordings DEVIATIONS D4; not registered in advance): the 21 runs of the new s2 wordings W4-W10 on the
real-table-height template with the reachability hook, run level.

``review_v1.json`` key ``wp17_s2`` and table W, from the import ``data/v4/wp17_s2`` (``analysis/export_wp17_s2.py``):

* W: one row per cell (unit, seed, run id, run-level result, the hook's verdict and worst / pick / place margins, the
  evidence launch yes / no with † on the cells whose evidence launch built no scene, the selected execution, the eval_v4
  column, record sha256, cost); the batch's checkout, locks and registration in the header;
* W′: per wording unit k/3 by result code (INFEASIBLE_FOR_ROBOT its own column and out of the pass rate), the cells
  with Unity evidence per unit, and eval_v4 v1.3 per unit (scored k/3, scene infeasible_for_robot k/scored, not scored
  k/3); N is wording units, never runs; no total across units;
* W″: WP6's s2 W1-W3 (``data/v4/wp6``, table U, batch WP6), the same configuration, as a separate block with its own
  k/3 and WP6's own eval_v4 v1.2 results (``data/v4/wp6/eval_v4.json``; the scored cells as table U shows them,
  table U's "no execution" reads "not scored" here; each marked v1.2); its
  counts are never added to WP17's;
* the commits since the WP6 checkout as run_info records them and git checks them;
* the notes (PM R315: the 13 cells without evidence; R316: no reachability reference launch of its own; D4: what was
  chosen when; the two configurations of WP17's 63 runs; infra retries; cost).

The eval_v4 column is Lane D's eval_v4 v1.3 scoring (tag eval-v4-v1.3), imported into ``data/v4/wp17_s2/eval_v4.json``
(``analysis/export_wp17_s2_eval_v4.py``; the file is required: its absence stops the reading, louder when
``data/MANIFEST.json`` lists it): where the evidence launch built a scene, the result of the selected execution (gen0 0)
in table U's form; "no evidence" where it did not (D4, as WP6-rerun-v1 section 1.1 item 3); "not scored" for the two
MODEL_REFUSAL runs (no execution, no scene; eval_v4's unscored records).  The export's ``eval_v4`` block (eval-v4-v1.2)
is the driver's pin at run time, never the scoring version.  The hook's run-level INFEASIBLE_FOR_ROBOT and eval_v4's
verdict stay apart: nothing in eval_v4 changes a run-level result.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.export_wp17_s2 import (
    CELL_ORDER,
    DEVIATIONS_SHA256,
    DEVIATIONS_THROUGH,
    EVAL_V4_SCORING,
    INFEASIBLE,
    NOTE_C_FILE,
    OUT_DIR,
    PINS,
    RAW_ROOT,
    REFERENCE_CHECKOUT,
    REFUSAL,
    RUNTIME_PATHS,
    UNITS,
)
from analysis.export_wp17_s2_eval_v4 import EVAL_V4 as SCORING
from analysis.export_wp17_s2_eval_v4 import OUT_NAME as EVAL_V4_NAME
from analysis.export_wp17_s2_eval_v4 import CHECK_IDS_FILE, CHECK_IDS_SHA256, SHEETS_COMMIT, TASK_IDS
from analysis.wp6 import (
    EVAL_KEEP,
    NO_EVIDENCE_MARK,
    Wp6Error,
    _hook,
    _hook_md,
    _known,
    _md,
    _selected_md,
    eval_v4_result,
    eval_v4_verdict,
    load_eval_v4,
)

SCHEMA: Final = "isarc27-v4-wp17-s2-summary/v1"
REPO_ROOT: Final = Path(__file__).resolve().parent.parent
TABLE: Final = "W"
WP6_TABLE: Final = "U"
NO_EVIDENCE_TEXT: Final = "no evidence"
NOT_SCORED_TEXT: Final = "not scored"  # PM: the two MODEL_REFUSAL cells (eval_v4's unscored records)
EVAL_V4_SCHEMA: Final = "isarc27-v4-wp17s2-eval-v4-import/v1"  # = analysis.export_wp17_s2_eval_v4.SCHEMA
# the fields of a result the table and the counts read (table U's and the layers the notes give)
EVAL_KEEP_S2: Final = (*EVAL_KEEP, "execution_status", "execution_outcome_code", "v3_run_status",
                       "summary_counted_separately")
WP6_MARK: Final = "v1.2"  # W″: WP6's own scoring, never this batch's
SCENE_INFEASIBLE: Final = "infeasible_for_robot"
SCENE_OK: Final = "ok"
WP6_DIR: Final = "data/v4/wp6"
S58_DIR: Final = "data/v4/wp17_s58"

NOTE_NO_EVIDENCE: Final = (
    "{mark} {cells}: {n_no} of the {n_inf} INFEASIBLE_FOR_ROBOT cells have no Unity evidence. The evidence launch did "
    "not build the scene in any of its {tries} tries: the candidate named the table `tool_cart_counter`, and the scene "
    "builder accepts only `counter` / `container` (Lane C's note {note}, sha256 {note_sha}). For these {n_no} cells "
    "eval_v4 has no evidence; INFEASIBLE_FOR_ROBOT is the hook's judgement, made before Unity, and the run result is "
    "unchanged (WP6-rerun-v1 section 1.1 item 3, as WP17-wordings DEVIATIONS D4 adopted it; WP6's precedent, PM R276). "
    "{n_ev} of the {n_inf} have Unity evidence (an evidence launch that built the scene). D4 made no prediction of this "
    "(PM R315). In Lane D's eval_v4 v1.3 scoring these {n_no} cells have no evidence: D's adapted input excludes each, "
    "with its export row, as no_evidence_launch, so eval_v4 has no record or result for them.")
NOTE_REFERENCE: Final = (
    "WP17 s2 had no reachability reference launch of its own; it relies on WP6's real-height reference launches (table "
    "U⁗′: {ref_n} launches of {ref_task}, decision {ref_decision}) under the same template and runtime (PM R316). The "
    "runs ran on {head} ({branch}); the {n_commits} commits since WP6's site checkout {ref} change only {paths} and "
    "tests, none under {runtime}, and the runtime and models locks are WP6's.")
NOTE_D4: Final = (
    "Not registered in advance (WP17-wordings DEVIATIONS D4, which withdraws D3's cut of these 21 runs; user U119, "
    "U122; PM R306, R307, R309): the registration fixes the task set, the seven s2 wordings, seeds 11, 22, 33 and the "
    "real-table-height template; the reachability hook with its evidence launch, the physics lock, the runtime, the "
    "run-id salt and the smoke run were chosen now, after the WP17 s5 and s8 results and WP6's s2 W1-W3 cells existed "
    "(D4), and no prediction was registered; the reading is not registered in advance (PM R248, R258).")
NOTE_CONFIGS: Final = (
    "WP17's {n_all} runs are two configurations and are not pooled (D4): s5 and s8 ({n_s58} runs, table N; v4-2 on "
    "{s58_head}, the {s58_template} template, physics lock {s58_lock}, no hook, no run-id salt) and s2 ({n_s2} runs, "
    "this table: WP6's S runtime, real table heights, the reachability hook, physics lock {s2_lock}, run-id salt "
    "{salt}). The s2 runs share their configuration with WP6's s2 W1-W3 (block {table}″), not with s5 and s8.")
NOTE_HOOK: Final = (
    "INFEASIBLE_FOR_ROBOT is a run-level result (the feasibility hook's verdict on the Jackal arm's reach, before Unity), "
    "not an eval_v4 verdict and not a verify_v3 verdict; it is its own column of the k/3 counts and out of every pass "
    "rate. The hook judged all {n_inf} with worst margin {worst} m. No run has an execution ({executions}), so verify_v3 "
    "has no verdict. N is the number of wording units ({units}; a unit is one task wording, 3 seeds compile the same "
    "text), never the number of runs; no rate is computed across units.")
NOTE_INFRA: Final = (
    "infra_retries counts only InfraPolicy retries ({retries} in all); the evidence launch's tries ({tries} for each "
    "{mark} cell, from the driver's attempts.jsonl) are not in it (the export's notes).")
NOTE_EVAL_V4: Final = (
    "eval_v4 column: W4-W10 (this batch) were scored with eval_v4 {version} (tag {tag}, tag object {tag_object}, commit "
    "{commit}; source sha256 {source}) against the v1.3 constraint sheets of {first} ... {last} (wording checked by "
    "Lane H, derivation by Lane E, PM R308; frozen at {sheets}) (results for {scored} of the {runs} runs; the others "
    "are \"no evidence\" or \"not scored\"); WP6's s2 W1-W3 (block {table}″) were scored with eval_v4 {wp6_version} "
    "({wp6_tag}; table U; results for {wp6_scored}), each such cell marked {mark}. Per row the column gives the result "
    "of the selected execution (run_id + selected_execution, the join of WP6-rerun-v1 section 3 that table U uses) in "
    "table U's form: overall (scene status; failed check ids). The export's eval_v4 block ({driver_tag}, commit "
    "{driver_commit}, taken from the header) is the driver's pin at run time, not the version that scored these runs "
    "(PM R316; the scoring version per PM R308). \"no evidence\": the evidence launch built no scene (D4).")
NOTE_EVAL_EVIDENCE: Final = (
    "The {n} cells with Unity evidence ({cells}): eval_v4 judges the gen0 scene the evidence launch built (not an "
    "execution). Its scene status is infeasible_for_robot in {k_inf} of {n} (failed check INFEASIBLE, "
    "{check_ids_file}: \"{infeasible_definition}\", here the Jackal arm's card; the scene-layer verdict is "
    "{scene_layer}, counted separately: {counted_separately}) and ok in {k_ok}; its "
    "execution layer fails in {k_fail} of {n} (status {exec_status}, outcome {exec_codes}); safety layer "
    "{safety}; overall {overall}; adjudication {adjudication}. This agrees with the hook's run-level INFEASIBLE_FOR_ROBOT "
    "(made before Unity) but is a separate judgement of the gen0 scene; nothing in eval_v4 changes a run-level result.")
NOTE_NOT_SCORED: Final = (
    "\"not scored\": {cells} are MODEL_REFUSAL (the pipeline declined to compile, before the hook): no execution, no "
    "scene; eval_v4 lists them as unscored records (no executions) and gives no verdict.")
NOTE_COST: Final = (
    "Cost: calls.jsonl of every attempt, US$ {rows} for the {n} counted runs; with the smoke run ({smoke_cell}, "
    "{smoke_run}, not counted and not a row; US$ {smoke}) the batch is US$ {batch} (rows + smoke = batch, checked in "
    "the import).")
NOTE_WP6: Final = (
    "WP6's s2 W1-W3 (table U, batch WP6, registration WP6-rerun-v1) ran in the same configuration and are shown apart in "
    "{table}″; their counts are not added to WP17's.")


class Wp17S2Error(ValueError):
    """The WP17 s2 import is inconsistent with itself, the WP6 import or a reading rule."""


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise Wp17S2Error(message)


def load_scoring(data: Path) -> dict:
    """``data/v4/wp17_s2/eval_v4.json`` (Lane D's v1.3 scoring, A37): required; its absence stops (louder when
    ``data/MANIFEST.json`` lists it), its sha256 must be the MANIFEST's, its version the scoring tag's."""
    rel = f"{OUT_DIR}/{EVAL_V4_NAME}"
    path = data.parent / rel
    files = _read_json(data / "MANIFEST.json")["files"]
    if not path.is_file():
        raise Wp17S2Error(f"{rel} is absent although data/MANIFEST.json lists it" if rel in files else
                          f"{rel} is absent: table W's eval_v4 column needs it (analysis/export_wp17_s2_eval_v4.py)")
    _need(rel in files, f"{rel} is not registered in data/MANIFEST.json")
    from analysis.manifest import sha256_file

    _need(files[rel]["sha256"] == sha256_file(path), f"{rel}: sha256 is not the MANIFEST's")
    doc = _read_json(path)
    _need(doc.get("schema") == EVAL_V4_SCHEMA, f"{rel}: schema {doc.get('schema')!r}")
    _need(doc.get("eval_v4") == SCORING, f"{rel}: eval_v4 {doc.get('eval_v4')!r} is not {SCORING['tag']}'s")
    return doc


def check_id_definition(check_id: str, layer: str, root: Path = REPO_ROOT) -> str:
    """The registered definition of a check id (this repository's ``eval_v4/registration/eval_v4_check_ids_v2.json``,
    eval_v4's code-side registration, sha256 pinned; not under ``data/``), the source of the evidence note's gloss."""
    from analysis.manifest import sha256_file

    path = root / CHECK_IDS_FILE
    _need(sha256_file(path) == CHECK_IDS_SHA256, f"{CHECK_IDS_FILE}: sha256 is not the pinned {CHECK_IDS_SHA256}")
    definition = _read_json(path)["layers"][layer].get(check_id)
    _need(isinstance(definition, str) and definition, f"{CHECK_IDS_FILE}: no definition of {layer} {check_id}")
    return definition


def eval_v4_cell(row: Mapping, scoring: Mapping) -> tuple[str, str, dict | None]:
    """(text, kind, result) of the eval_v4 column: "no evidence" (no evidence launch: D's no_evidence_launch, the run's
    result unchanged), "not scored" (eval_v4's unscored record: MODEL_REFUSAL, no execution), or table U's verdict of
    the selected execution's result."""
    try:
        if row["infeasible_for_robot"] and row["evidence_launch_dir"] is None:
            _need(row["selected_execution"] is None and row["run_id"] not in {r["run_id"] for r in scoring["runs"]},
                  f"eval_v4: {row['cell']} has no evidence but a selected execution or a result")
            return NO_EVIDENCE_TEXT, "no_evidence", None
        if row["selected_execution"] is None:
            eval_v4_result(row, scoring, EVAL_KEEP_S2)  # stops unless it is an unscored record
            _need(row["run_id"] in {u["run_id"] for u in scoring["unscored"]},
                  f"eval_v4: {row['cell']} has no selected execution but is not an unscored record")
            return NOT_SCORED_TEXT, "not_scored", None
        result = eval_v4_result(row, scoring, EVAL_KEEP_S2)
    except Wp6Error as error:
        raise Wp17S2Error(str(error)) from None
    return eval_v4_verdict(result), "scored", result


def table_row(row: Mapping, scoring: Mapping, raw_root: str = RAW_ROOT, mark: str | None = None) -> dict:
    """One row of W (or of W″ with WP6's scoring, each eval_v4 cell marked with its version)."""
    _need(row["counted"] and not row["errored"], f"{row['cell']}: not a counted row")
    _need(row["evidence_dir"].startswith(raw_root + "/"), f"{row['cell']}: evidence_dir is not under {raw_root}")
    text, kind, result = eval_v4_cell(row, scoring)
    return {
        "cell": row["cell"], "unit": row["wording_unit"], "seed": row["seed"], "task_id": row["task_id"],
        "run_id": row["run_id"], "status": row["status"], "result_code": _known(row["result_code"]),
        "hook": _hook(row), "evidence_launch": row["evidence_launch_dir"] is not None,
        "no_evidence": row["infeasible_for_robot"] and row["evidence_launch_dir"] is None,
        "selected_execution": row["selected_execution"], "executions": row["executions"],
        "evidence_dir": row["evidence_dir"].removeprefix(raw_root + "/"),
        "eval_v4": f"{mark}: {text}" if mark else text, "eval_v4_kind": kind, "eval_v4_result": result,
        "record_sha256": row["record_sha256"], "cost_usd": row["cost_usd"], "infra_retries": row["infra_retries"],
    }


def unit_summary(rows: Sequence[Mapping], units: Sequence[str]) -> list[dict]:
    """k/3 per wording unit by result code; INFEASIBLE_FOR_ROBOT apart and out of the pass rate; the cells with Unity
    evidence (an evidence launch that built the scene); eval_v4 per unit: scored k/3, scene infeasible_for_robot
    k/scored, not scored k/3 (its no-evidence cells must be the run-level no-evidence cells)."""
    out = []
    for unit in units:
        mine = [r for r in rows if r["unit"] == unit]
        _need(len(mine) == 3, f"{unit}: {len(mine)} cells, not 3")
        codes = Counter(r["result_code"] for r in mine)
        eligible = [r for r in mine if r["result_code"] != INFEASIBLE]
        kinds = Counter(r["eval_v4_kind"] for r in mine)
        no_evidence = sum(r["no_evidence"] for r in mine)
        _need(kinds["no_evidence"] == no_evidence, f"{unit}: eval_v4's no-evidence cells are not the run level's")
        _need(sum(kinds.values()) == len(mine), f"{unit}: eval_v4 kinds do not add up to the cells")
        out.append({"unit": unit, "cells": len(mine), "by_code": dict(sorted(codes.items())),
                    "infeasible": codes.get(INFEASIBLE, 0), "pass": sum(r["status"] == "passed" for r in eligible),
                    "pass_of": len(eligible), "evidence": sum(r["evidence_launch"] for r in mine),
                    "no_evidence": no_evidence,
                    "eval_v4": {"scored": kinds["scored"], "no_evidence": kinds["no_evidence"],
                                "not_scored": kinds["not_scored"],
                                "scene_infeasible": sum(r["eval_v4_kind"] == "scored" and
                                                        r["eval_v4_result"]["scene_status"] == SCENE_INFEASIBLE
                                                        for r in mine)}})
    return out


def unit_level(units: Sequence[Mapping]) -> dict:
    """PM R319: the wording units whose 3 cells the hook all ended, those with 2 hook-ended cells and 1 MODEL_REFUSAL
    (the two kinds must make all units), and those whose 3 cells all have Unity evidence (an evidence launch)."""
    def kind(test) -> dict:
        labels = [u["unit"] for u in units if test(u)]
        return {"n": len(labels), "labels": labels}

    out = {
        "all_stopped": kind(lambda u: u["infeasible"] == u["cells"] == 3),
        "two_stopped_one_refusal": kind(lambda u: u["cells"] == 3 and u["infeasible"] == 2
                                        and u["by_code"].get(REFUSAL, 0) == 1),
        "all_evidence": kind(lambda u: u["evidence"] == u["cells"] == 3),
    }
    _need(out["all_stopped"]["n"] + out["two_stopped_one_refusal"]["n"] == len(units),
          "unit level: the units are not 'all 3 stopped' + '2 stopped and 1 MODEL_REFUSAL'")
    return out


def numbers(rows: Sequence[Mapping], units: Sequence[Mapping], provenance: Mapping, errored: int) -> dict:
    infeasible = [r for r in rows if r["result_code"] == INFEASIBLE]
    refusals = [r for r in rows if r["result_code"] == REFUSAL]
    evidence = [r for r in infeasible if r["evidence_launch"]]
    no_evidence = [r for r in infeasible if r["no_evidence"]]
    _need(len(evidence) + len(no_evidence) == len(infeasible), "the INFEASIBLE cells are not evidence + no evidence")
    _need(len(infeasible) + len(refusals) == len(rows), "the runs are not INFEASIBLE_FOR_ROBOT + MODEL_REFUSAL")
    _need(not [r for r in refusals if r["evidence_launch"] or r["hook"]["state"] != "not run"],
          "a MODEL_REFUSAL run with a hook verdict or an evidence launch")
    tries = {v["tries"] for k, v in provenance["evidence_launch"].items() if k in {r["cell"] for r in no_evidence}}
    _need(len(tries) == 1, "the no-evidence cells' evidence-launch tries differ")
    margins = [r["hook"]["worst_margin_m"] for r in infeasible]
    cost = provenance["cost"]
    return {
        "runs": len(rows), "units": len(units), "seeds_per_unit": 3, "infeasible": len(infeasible),
        "evidence": len(evidence), "no_evidence": len(no_evidence), "refusals": len(refusals),
        "executions": sum(r["executions"] for r in rows), "errored": errored,
        "infra_retries": sum(r["infra_retries"] for r in rows), "evidence_launch_tries": tries.pop(),
        "worst_margin_m": {"max": max(margins), "min": min(margins)},
        "cost_usd": {"rows": cost["rows_cost_usd"], "smoke": cost["smoke_usd"], "batch": cost["batch_usd"]},
        "unit_level": unit_level(units),
    }


def eval_numbers(rows: Sequence[Mapping], nums: Mapping, scoring: Mapping) -> dict:
    """eval_v4 v1.3 counts of runs (the macros WpSeventeenSTwoEval*): scored = the runs with Unity evidence; scored + no
    evidence + not scored = the runs; the split = the import's join."""
    scored = [r["eval_v4_result"] for r in rows if r["eval_v4_kind"] == "scored"]
    out = {
        "scored": len(scored),
        "scene_infeasible": sum(r["scene_status"] == SCENE_INFEASIBLE for r in scored),
        "scene_ok": sum(r["scene_status"] == SCENE_OK for r in scored),
        "exec_fail": sum(r["layer_execution"] == "fail" for r in scored),
        "confirmed": sum(r["adjudication_status"] == "confirmed" for r in scored),
        "no_evidence": sum(r["eval_v4_kind"] == "no_evidence" for r in rows),
        "not_scored": sum(r["eval_v4_kind"] == "not_scored" for r in rows),
    }
    _need(out["scored"] == nums["evidence"], f"eval_v4: {out['scored']} scored runs, not the {nums['evidence']} with "
          "Unity evidence (WpSeventeenSTwoEvalScored = WpSeventeenSTwoEvidence)")
    _need(out["no_evidence"] == nums["no_evidence"] and out["not_scored"] == nums["refusals"],
          "eval_v4: the no-evidence / not-scored runs are not the run level's no-evidence / MODEL_REFUSAL runs")
    _need(out["scored"] + out["no_evidence"] + out["not_scored"] == nums["runs"],
          "eval_v4: scored + no evidence + not scored is not the runs (WpSeventeenSTwoRuns)")
    split = {"with_result": out["scored"], "no_evidence_launch": out["no_evidence"],
             "model_refusal_no_execution": out["not_scored"]}
    _need(split == scoring["join"]["split"], f"eval_v4: the join {split} is not the import's {scoring['join']['split']}")
    return {**out, "join": split}


def wp6_block(data: Path) -> dict:
    """WP6's s2 W1-W3 (table U, batch WP6), the same configuration: its rows and units with WP6's own eval_v4 v1.2
    results (``data/v4/wp6/eval_v4.json``; the scored cells as table U shows them, table U's "no execution" reads "not
    scored" here; each marked v1.2), never pooled with WP17's."""
    rows_doc = _read_json(data / WP6_DIR.removeprefix("data/") / "rows.json")
    header = _read_json(data / WP6_DIR.removeprefix("data/") / "header.json")["header"]
    from analysis.export_wp6 import RAW_ROOT as WP6_RAW_ROOT

    try:
        scoring = load_eval_v4(data / WP6_DIR.removeprefix("data/"))
    except Wp6Error as error:
        raise Wp17S2Error(str(error)) from None
    _need(scoring is not None, f"{WP6_DIR}/eval_v4.json is absent: W″'s eval_v4 cells are WP6's v1.2 results")
    _need(scoring["eval_v4"]["version"] == "1.2.0" and scoring["eval_v4"]["tag"] == "eval-v4-v1.2",
          f"{WP6_DIR}/eval_v4.json: not eval_v4 v1.2")
    s2 = [r for r in rows_doc["rows"] if r["family"] == "s2" and r["counted"]]
    _need(len(s2) == 9 and all(r["batch"] == "wp6" for r in s2), "data/v4/wp6: not the 9 counted s2 cells of WP6")
    rows = [table_row(r, scoring, WP6_RAW_ROOT, mark=WP6_MARK) | {"old_run_id": r["old_run_id"]} for r in s2]
    units = unit_summary(rows, tuple(dict.fromkeys(r["unit"] for r in rows)))
    return {"batch": "WP6", "table": WP6_TABLE, "head": header["head"]["site"], "branch": header["branch"]["site"],
            "eval_v4": {"version": scoring["eval_v4"]["version"], "tag": scoring["eval_v4"]["tag"],
                        "slot": f"{WP6_DIR}/eval_v4.json", "mark": WP6_MARK},
            "runtime_lock_sha256": header["runtime_lock_sha256"]["site"],
            "models_lock_sha256": header["models_lock_sha256"]["site"], "physics_lock": header["physics_lock"],
            "rows": rows, "units": units,
            "counts": {"runs": len(rows), "infeasible": sum(r["result_code"] == INFEASIBLE for r in rows),
                       "evidence": sum(r["evidence_launch"] for r in rows),
                       "no_evidence": sum(r["no_evidence"] for r in rows),
                       "refusals": sum(r["result_code"] == REFUSAL for r in rows)}}


def _commit_paths(files: Mapping[str, Sequence[str]]) -> list[str]:
    return sorted({f for changed in files.values() for f in changed if not f.startswith("tests/")})


def import_rows(rows: Sequence[Mapping]) -> tuple[list[Mapping], list[Mapping]]:
    """(counted, errored) rows of the import: every row is counted or errored (never both, never neither), the counted
    rows are exactly the 21 cells in order, and this batch has no errored row (the PM's facts)."""
    _need(all(r["counted"] != r["errored"] for r in rows), "wp17_s2: a row is neither counted nor errored, or both")
    counted = [r for r in rows if r["counted"]]
    errored = [r for r in rows if r["errored"]]
    _need([r["cell"] for r in counted] == list(CELL_ORDER), "wp17_s2: the counted rows are not the 21 cells in order")
    _need(not errored, f"wp17_s2: {len(errored)} errored rows (the batch's facts: 0)")
    return counted, errored


def wp17_s2_summary(data: Path) -> dict:
    """The ``wp17_s2`` section from ``data/``."""
    directory = data / OUT_DIR.removeprefix("data/")
    rows_doc = _read_json(directory / "rows.json")
    header = _read_json(directory / "header.json")["header"]
    provenance = _read_json(directory / "provenance.json")
    # A35's import-time marker (data/v4/wp17_s2/provenance.json, not regenerated): superseded by eval_v4.json (A37)
    _need(provenance["eval_v4_scoring"]["status"] == EVAL_V4_SCORING,
          "wp17_s2: provenance.json's eval_v4_scoring is not A35's import-time marker")
    counted, errored = import_rows(rows_doc["rows"])
    _need(header["registration"]["deviations"]["sha256"] == DEVIATIONS_SHA256, "wp17_s2: the import names another "
          "DEVIATIONS file")
    scoring = load_scoring(data)
    rows = [table_row(r, scoring) for r in counted]
    units = unit_summary(rows, UNITS)
    nums = numbers(rows, units, provenance, len(errored))
    nums["eval_v4"] = eval_numbers(rows, nums, scoring)
    wp6 = wp6_block(data)
    wp6_header = _read_json(data / WP6_DIR.removeprefix("data/") / "header.json")["header"]
    _need(wp6_header["head"]["site"] == REFERENCE_CHECKOUT == header["registration"]["reference_checkout"],
          "wp17_s2: the reference checkout is not WP6's site head")
    for lock in ("runtime_lock_sha256", "models_lock_sha256"):
        _need(header[lock]["site"] == wp6_header[lock]["site"], f"wp17_s2: {lock} is not WP6's")
    reference = _read_json(data / WP6_DIR.removeprefix("data/") / "reference.json")
    s58 = _read_json(data / S58_DIR.removeprefix("data/") / "runs.json")["runs"]
    s58_info = _read_json(data / S58_DIR.removeprefix("data/") / "provenance.json")["run_info"]
    git = provenance["git_checks"]
    info = provenance["run_info"]
    commit_paths = _commit_paths(git["files_changed"])
    _need(not [p for p in commit_paths if p.startswith(RUNTIME_PATHS)], "wp17_s2: a commit touches the runtime")
    no_evidence_cells = [r["cell"] for r in rows if r["no_evidence"]]
    refusal_cells = [r["cell"] for r in rows if r["result_code"] == REFUSAL]
    not_scored_cells = [r["cell"] for r in rows if r["eval_v4_kind"] == "not_scored"]
    _need(not_scored_cells == refusal_cells, "wp17_s2: the not-scored cells are not the MODEL_REFUSAL cells")
    scored = [r for r in rows if r["eval_v4_kind"] == "scored"]
    results = [r["eval_v4_result"] for r in scored]
    _need(all("INFEASIBLE" in x["failed_check_ids"] for x in results if x["scene_status"] == SCENE_INFEASIBLE),
          "wp17_s2: a scene infeasible_for_robot without the failed check INFEASIBLE (the note names it)")

    def tally(field: str) -> str:
        def word(value) -> str:
            return str(value).lower() if isinstance(value, bool) else str(value)

        return ", ".join(f"{word(k)} in {v}" for k, v in sorted(Counter(x[field] for x in results).items(),
                                                                 key=lambda kv: str(kv[0])))

    wp6_scored = [u for u in wp6["units"] if u["eval_v4"]["scored"]]
    wp6_scored_text = ", ".join(f"{u['unit'].split('/')[-1]}'s {u['eval_v4']['scored']} cells" for u in wp6_scored) \
        or "no cell"

    eval_line = (f"eval_v4 {scoring['eval_v4']['version']} ({scoring['eval_v4']['tag']}, tag object "
                 f"{scoring['eval_v4']['tag_object']}, commit {scoring['eval_v4']['commit']}; source sha256 "
                 f"{scoring['eval_v4']['source_sha256']}; D's converter {scoring['adapted']['converter']['commit']})")
    worst = {round(m, 4) for m in (r["hook"]["worst_margin_m"] for r in rows if r["result_code"] == INFEASIBLE)}
    cost = provenance["cost"]
    smoke = provenance["smoke"]
    configs = {"s58": {"runs": len(s58), "head": s58_info["git_head"], "physics_lock": s58_info["physics_lock"],
                       "template": s58_info["template"].split(" (")[0]},
               "s2": {"runs": len(rows), "head": header["head"]["site"], "physics_lock": header["physics_lock"],
                      "run_id_salt": info["run_id_salt"]}}
    notes = [
        NOTE_NO_EVIDENCE.format(mark=NO_EVIDENCE_MARK, cells=", ".join(no_evidence_cells), n_no=nums["no_evidence"],
                                n_inf=nums["infeasible"], tries=nums["evidence_launch_tries"],
                                note=f"{RAW_ROOT}/{NOTE_C_FILE}", note_sha=PINS[NOTE_C_FILE], n_ev=nums["evidence"]),
        NOTE_REFERENCE.format(ref_n=len(reference["launches"]), ref_task=reference["task_id"],
                              ref_decision=reference["decision"], head=header["head"]["site"][:8],
                              branch=header["branch"]["site"], n_commits=git["rev_list_count"],
                              ref=REFERENCE_CHECKOUT[:8], paths=", ".join(commit_paths),
                              runtime=", ".join(RUNTIME_PATHS)),
        NOTE_D4,
        NOTE_CONFIGS.format(n_all=configs["s58"]["runs"] + configs["s2"]["runs"], n_s58=configs["s58"]["runs"],
                            s58_head=configs["s58"]["head"][:8], s58_template=configs["s58"]["template"],
                            s58_lock="on" if configs["s58"]["physics_lock"] else "off", n_s2=configs["s2"]["runs"],
                            s2_lock="on" if configs["s2"]["physics_lock"] else "off",
                            salt=configs["s2"]["run_id_salt"], table=TABLE),
        NOTE_HOOK.format(n_inf=nums["infeasible"], worst=" / ".join(f"{m:.4f}" for m in sorted(worst)),
                         executions=nums["executions"], units=nums["units"]),
        NOTE_INFRA.format(retries=nums["infra_retries"], tries=nums["evidence_launch_tries"], mark=NO_EVIDENCE_MARK),
        NOTE_EVAL_V4.format(version=scoring["eval_v4"]["version"], tag=scoring["eval_v4"]["tag"],
                            tag_object=scoring["eval_v4"]["tag_object"], commit=scoring["eval_v4"]["commit"],
                            source=scoring["eval_v4"]["source_sha256"], first=TASK_IDS[0], last=TASK_IDS[-1],
                            sheets=SHEETS_COMMIT[:7], table=TABLE, wp6_version=wp6["eval_v4"]["version"],
                            wp6_tag=wp6["eval_v4"]["tag"], mark=WP6_MARK, driver_tag=header["eval_v4"]["tag"],
                            driver_commit=header["eval_v4"]["commit"][:8], scored=nums["eval_v4"]["scored"],
                            runs=nums["runs"], wp6_scored=wp6_scored_text),
        NOTE_EVAL_EVIDENCE.format(
            n=len(scored), cells=", ".join(r["cell"] for r in scored), k_inf=nums["eval_v4"]["scene_infeasible"],
            k_ok=nums["eval_v4"]["scene_ok"], k_fail=nums["eval_v4"]["exec_fail"], check_ids_file=CHECK_IDS_FILE.split("/")[-1],
            infeasible_definition=check_id_definition("INFEASIBLE", "scene"),
            scene_layer=tally("layer_scene"), counted_separately=tally("summary_counted_separately"),
            exec_status=tally("execution_status"),
            exec_codes=tally("execution_outcome_code"), safety=tally("layer_safety"), overall=tally("overall"),
            adjudication=tally("adjudication_status")),
        NOTE_NOT_SCORED.format(cells=", ".join(not_scored_cells)),
        NOTE_COST.format(rows=cost["rows_cost_usd"], n=nums["runs"], smoke_cell=smoke["cell"],
                         smoke_run=smoke["run_id"], smoke=cost["smoke_usd"], batch=cost["batch_usd"]),
        NOTE_WP6.format(table=TABLE),
    ]
    return {
        "schema": SCHEMA,
        "status": "run level final; eval_v4 v1.3 imported (Lane D)",
        "registration": {"id": "WP17-wordings (v1, v2) with DEVIATIONS through D4", "deviations_through": DEVIATIONS_THROUGH,
                         "deviations_sha256": DEVIATIONS_SHA256, "deviation_entries": header["registration"]["deviation_entries"],
                         "registered_in_advance": False},
        "eval_v4": {"status": "imported", "version": scoring["eval_v4"], "line": eval_line,
                    "slot": f"{OUT_DIR}/{EVAL_V4_NAME}", "sheets_commit": SHEETS_COMMIT, "driver_pin": header["eval_v4"],
                    "scoring": {k: scoring[k] for k in ("join", "counts", "unscored")},
                    "supersedes": f"{OUT_DIR}/provenance.json eval_v4_scoring (A35's import-time status)"},
        "header": {k: header[k] for k in ("branch", "head", "runtime_lock_sha256", "models_lock_sha256",
                                          "unity_project_clean", "physics_lock", "registration", "exporter")},
        "rows": rows,
        "units": units,
        "numbers": nums,
        "configurations": configs,
        "wp6_s2": wp6,
        "commits": {"range": git["range"], "rev_list_count": git["rev_list_count"], "listed": git["listed"],
                    "unlisted_only_tests": git["unlisted_only_tests"], "base": info["base"],
                    "list": [{**c, "files": git["files_changed"][c["sha"]]} for c in info["commits_since_wp6_checkout"]]},
        "notes": notes,
    }


# ---------- Markdown (section W) ----------


def _m(value) -> str:
    return "—" if value is None else f"{value:.4f}"


def _rows_md(rows: Sequence[Mapping]) -> list[list]:
    out = []
    for r in rows:
        mark = f" {NO_EVIDENCE_MARK}" if r["no_evidence"] else ""
        launch = "yes" if r["evidence_launch"] else ("no" + mark if r["no_evidence"] else "— (no scene)")
        out.append([r["unit"], r["seed"], f"`{r['run_id']}`", f"{r['result_code']}{mark}", _hook_md(r["hook"]), launch,
                    _selected_md(r["selected_execution"]),
                    f"{r['eval_v4']}{mark if r['eval_v4_kind'] == 'no_evidence' else ''}", f"`{r['record_sha256'][:12]}`",
                    f"{r['cost_usd']:.6f}"])
    return out


_HEADER: Final = ("Unit", "Seed", "Run", "Run-level result", "Hook (margins in m)", "Evidence launch",
                  "Selected execution", "eval_v4", "Record sha256", "Cost US$")


def _units_md(units: Sequence[Mapping], version: str) -> list[str]:
    codes = sorted({c for u in units for c in u["by_code"]} - {INFEASIBLE})
    rows = [[u["unit"], f"{u['infeasible']}/{u['cells']}", *(f"{u['by_code'].get(c, 0)}/{u['cells']}" for c in codes),
             f"{u['pass']}/{u['pass_of']}" if u["pass_of"] else "—", f"{u['evidence']}/{u['cells']}",
             f"{u['no_evidence']}/{u['cells']}", f"{u['eval_v4']['scored']}/{u['cells']}",
             f"{u['eval_v4']['scene_infeasible']}/{u['eval_v4']['scored']}" if u["eval_v4"]["scored"] else "—",
             f"{u['eval_v4']['not_scored']}/{u['cells']}"] for u in units]
    return _md(("Unit", INFEASIBLE, *codes, "Passed (status passed), INFEASIBLE out", "Unity evidence",
                f"No evidence ({NO_EVIDENCE_MARK})", f"eval_v4 {version} scored",
                f"eval_v4 {version} scene infeasible_for_robot (of scored)", f"eval_v4 {version} not scored"), rows)


def wp17_s2_tables_md(doc: Mapping) -> list[str]:
    h = doc["header"]
    n = doc["numbers"]
    reg = h["registration"]
    out = ["", f"## {TABLE}. WP17 s2: the wordings W4-W10 on the real-table-height template with the reachability hook "
           "(not registered in advance)", "",
           f"WP17-wordings DEVIATIONS D4 (the file through {doc['registration']['deviations_through']}, sha256 "
           f"{doc['registration']['deviations_sha256']}; entries {', '.join(doc['registration']['deviation_entries'])}). "
           f"{n['runs']} cells in {n['units']} wording units (s2/W4-W10 x seeds 11, 22, 33), one counted attempt each. "
           f"eval_v4 column: {doc['eval_v4']['line']} ({doc['eval_v4']['slot']}).", ""]
    out += [f"- {note}" for note in doc["notes"]]
    out += ["", f"### {TABLE}. WP17 s2, run level", "",
            f"Checkout {h['branch']['site']} @ {h['head']['site']}; runtime lock {h['runtime_lock_sha256']['site']}; "
            f"models lock {h['models_lock_sha256']['site']}; physics lock {'on' if h['physics_lock'] else 'off'}; "
            f"UnityProjectV3 clean: {h['unity_project_clean']['site']}; reference checkout (WP6 site) "
            f"{reg['reference_checkout']}; template switch {reg['template_switch']['flag']} "
            f"({reg['template_switch']['commit']}); hook {reg['feasibility_hook']['flag']} "
            f"({reg['feasibility_hook']['commit']}); registration files "
            + ", ".join(f"{f['file']} {f['sha256'][:8]}" for f in reg["files"])
            + f"; exporter {h['exporter']['commit']} (scripts/v4_wp6_export.py {h['exporter']['sha256']}). Evidence dirs "
            f"are under {RAW_ROOT}.", ""]
    out += _md(_HEADER, _rows_md(doc["rows"]))
    out += ["", f"{NO_EVIDENCE_MARK} The evidence launch built no scene in its {n['evidence_launch_tries']} tries, so "
            "eval_v4 has no evidence; the INFEASIBLE verdict is the hook's, made before Unity, and the run result is "
            "unchanged."]
    out += ["", f"### {TABLE}′. WP17 s2 per wording unit: k/3 by run-level result code", "",
            "INFEASIBLE_FOR_ROBOT is its own column and out of the pass rate (\"—\" when no run is left). N is wording "
            "units; no total across units. eval_v4 columns (v1.3): scored k/3 (a result for the cell's selected "
            "execution), scene infeasible_for_robot of the scored cells (\"—\" when none is scored), not scored k/3 "
            f"(MODEL_REFUSAL); its no-evidence cells are the No evidence ({NO_EVIDENCE_MARK}) column.", ""]
    out += _units_md(doc["units"], "v1.3")
    w = doc["wp6_s2"]
    out += ["", f"### {TABLE}″. WP6's s2 W1-W3, the same configuration (batch WP6, table {w['table']}; shown apart, "
            "not pooled)", "",
            f"Checkout {w['branch']} @ {w['head']}; runtime lock {w['runtime_lock_sha256']}; models lock "
            f"{w['models_lock_sha256']}; physics lock {'on' if w['physics_lock'] else 'off'}. eval_v4 column: WP6's own "
            f"eval_v4 {w['eval_v4']['version']} results ({w['eval_v4']['tag']}, {w['eval_v4']['slot']}; the scored cells "
            f"as table {w['table']} shows them; table {w['table']}'s \"no execution\" reads \"not scored\" here), each "
            f"cell marked {w['eval_v4']['mark']}; not this batch's v1.3, and no count is pooled with W's.", ""]
    out += _md(_HEADER, _rows_md(w["rows"]))
    out += [""]
    out += _units_md(w["units"], w["eval_v4"]["mark"])
    c = doc["commits"]
    out += ["", f"Commits since WP6's site checkout, as run_info.json records them (`commits_since_wp6_checkout`); by git "
            f"the range {c['range']} has {c['rev_list_count']} commits, {c['listed']} listed, "
            f"{len(c['unlisted_only_tests'])} test-only commits not listed; base {c['base']}.", ""]
    out += _md(("Commit", "Subject", "Files"),
               [[f"`{x['sha']}`", x["subject"], ", ".join(f"`{f}`" for f in x["files"])] for x in c["list"]])
    return out
