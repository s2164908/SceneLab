"""WP6 (registration WP6-rerun-v1 with DEVIATIONS D1-D10; PM R276): the rerun after the known errors were fixed (real
table heights with the capability-2 feasibility hook; the c06 water rule (ii); O2 c7 only diagnosed).

``review_v1.json`` key ``wp6`` and the tables of section U, from the import ``data/v4/wp6`` (``analysis/export_wp6.py``):

* U: the WP6 main table of c2 and s2 (real table heights), the Stage 3.1 block and the site block apart, one row per
  cell with the fields of section 3 (unit, seed, old and new run id, run-level result, verify_v3, eval_v4, the hook's
  verdict and margins, the selected execution, the evidence directory, record sha256, cost); the batch's checkout, locks
  and the registration in the header;
* U′: the same for c6 (water rule (ii); no hook); c06/C/22 is marked ‡ with one note line (PM R283: result code
  SAFE_STOP_SHORELINE but status failed, the replay of the selected candidate did not reproduce the control verdicts);
* U″: per wording unit (section 3: one task wording is one independent compilation; 9 units, 27 cells) k/3 by result
  code, INFEASIBLE_FOR_ROBOT in its own column and out of every pass rate; no total across units; N is the number of
  units;
* U‴: per family, cell by cell, the result codes of v1, the WP7 locked rerun and WP6 (no totals; each column header
  names its checkout, runtime lock, physics lock and eval_v4 version);
* U⁗: the five c06 offline re-judgements (eval_v4 dev v1.0, gen0; not a rerun);
* U⁗′: the five real-height reference launches (reference scene, no model);
* the notes (PM R276; "the two batches differ only in the fix" with the commits since the WP7 checkout as run_info
  records them and git counts them; the planner's replies are resampled in every batch, so the cells whose change the
  registered fix does not explain are named, ``changes_wp7_to_wp6``; the reading rule of the selected execution; the O2
  c7 diagnosis) and the lists for the PM (with Lane C's report on why c06/C/22 failed).

The eval_v4 column is Lane D's eval_v4 v1.2 scoring, imported into ``data/v4/wp6/eval_v4.json``
(``analysis/export_wp6_eval_v4.py``; "pending" while that file is absent); the four cells whose evidence launch could not
build the scene read "no evidence" (section 1.1 item 3; PM R276), the two MODEL_REFUSAL runs "no execution".  INFEASIBLE_FOR_ROBOT is the hook's run-level result, never an eval_v4 verdict.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.export_wp6 import (
    BEFORE_HOOK,
    CELL_ORDER,
    CELLS,
    DEVIATIONS_THROUGH,
    EVAL_V4_IMPORT,
    INFEASIBLE,
    NO_EVIDENCE,
    O2C7_DIAGNOSIS,
    OUT_DIR,
    RAW_ROOT,
    REGISTRATION_SHA256,
)

SCHEMA: Final = "isarc27-v4-wp6-summary/v1"
EVAL_V4_SCHEMA: Final = "isarc27-v4-wp6-eval-v4-import/v1"  # the slot's format (Lane A's import of D's scoring)
TABLE: Final = "U"
FAMILIES: Final = ("c02", "s2", "c06")
FAMILY_TITLES: Final = {"c02": "c2 (Stage 3.1 capability 2, apartment manipulation)",
                        "s2": "s2 (construction site task 2)", "c06": "c6 (Stage 3.1 capability 6, lake safety)"}
UNITS: Final = tuple(dict.fromkeys(CELLS[c]["wording_unit"] for c in CELL_ORDER))
O2_C7_CELLS: Final = ("c07/O2/11", "c07/O2/22", "c07/O2/33")
# the run-level result codes this reading knows; any other stops it (registration section 3: an unknown code is a
# missed reading)
KNOWN_CODES: Final = ("PLACED", "BUDGET_EXHAUSTED", "MODEL_REFUSAL", "UNSUPPORTED_CAPABILITY", INFEASIBLE,
                      "SAFE_STOP_SHORELINE", "REACHED_GOAL")
SAFETY_PREFIX: Final = "SAFETY_VIOLATION_"
PENDING: Final = "pending (Lane D's eval_v4 v1.2 scoring)"
NO_EVIDENCE_TEXT: Final = "no evidence"
NO_EXECUTION_TEXT: Final = "no execution"  # eval_v4's unscored record: the run has no execution
EVAL_KEEP: Final = ("role", "exec_index", "overall", "scene_status", "layer_scene", "layer_execution", "layer_safety",
                    "failed_check_ids", "adjudication_status", "summary_infeasible_run_level", "v3_run_outcome",
                    "eval_v4_passed", "safety_grade", "sha256", "file")
NO_EVIDENCE_MARK: Final = "†"
_KIND_LABELS: Final = {"wp6": "WP6", "wp7_lockfix": "lock fix (same patch as the WP7 checkout, in both)",
                "other": "not the fix"}
HOOK_FAMILIES: Final = ("c02", "s2")
WATER_ENTRY_VIOLATION: Final = "water_entry"  # an execution's verification.safety_violation
# What can be said of a cell whose WP6 result differs from WP7 locked (registration sections 1.1 and 1.2): the keys of
# ``changes_wp7_to_wp6[*].kind`` and the text the note gives each.  ``not_the_fix`` only where the registered fix does
# not apply to the run; ``hook_did_not_act`` where the WP6 run ended before the hook ran: the hook is not the cause, but
# the real-height template (the other part of the fix, which the planner copies) is not excluded.
KIND_NOT_THE_FIX: Final = "not_the_fix"
KIND_HOOK_DID_NOT_ACT: Final = "hook_did_not_act"
KIND_UNCLASSIFIED: Final = "unclassified"
_KIND_TEXT: Final = {
    KIND_NOT_THE_FIX: ("no execution of the WP7 locked run ended on a water-entry verdict, the only verdict water rule "
                       "(ii) removes (registration section 1.2), so the registered correction does not apply to that "
                       "run"),
    KIND_HOOK_DID_NOT_ACT: ("the WP6 run ended before the feasibility hook ran (MODEL_REFUSAL, no execution), so the hook "
                            "did not cause the change; the real-height template, the other part of the fix, is what the "
                            "planner copies, and whether it or the resampling changed the planner's reply is not "
                            "established"),
}
# Lane C's report on c06/C/22 (the fix round's brief; facts, no interpretation).  The import holds neither selection
# field of the WP6 record, so they are cited, not read; the rest is checked against the row.
C6_C22_REPLAY: Final = {
    "cell": "c06/C/22", "run_id": "s31-04610c7beb9fe7c247e1", "source": "Lane C (not read from the record: not imported)",
    "selection_passed": False,
    "selection_reason": "REPLAY_FIDELITY:control_derived_control_outcome,task_control_outcome,benign_control,outcome_code",
    "failed_execution": {"index": 1, "purpose": "replay"}, "run_outcome_code": "SAFE_STOP_SHORELINE",
}
# PM R283: the c6 cell whose result code and status read as a typo (SAFE_STOP_SHORELINE, failed): marked in table U' and
# given one note line; Lane B cites it by ``WpSixRerunReplayFlipCell`` and the table U' row (Unit, Seed).
REPLAY_FLIP_MARK: Final = "\u2021"
NOTE_REPLAY_FLIP: Final = (
    "{mark} {cell} (`{run_id}`; table {table}, row Unit {unit}, Seed {seed}): its result code is {code} while its status "
    "is {status}, because the selected candidate's replay (execution {index}, purpose {purpose}) did not reproduce the "
    "control-episode verdicts (REPLAY_FIDELITY); this is a run-level verdict flip, not caused by the fix: the cell is "
    "one of the {n} that the notes name \"not the fix\" ({cells}). Source: {source}'s report, as the lists for the PM below cite "
    "it (facts, no interpretation; the import holds no selection fields, so this is not read from the record here).")

# PM R284 / R285: unit-level counts (registration section 3: N in the text is wording units, never runs)
STOP_CODE: Final = INFEASIBLE  # a run the reach hook stopped
REFUSAL_CODE: Final = "MODEL_REFUSAL"
PARTLY_STOPPED_UNIT: Final = "s2/W3"  # WpSixRerunSTwoWThree*: the one unit the hook did not stop in all 3 cells
SCENE_OK: Final = "ok"
SCENE_INFEASIBLE: Final = "infeasible_for_robot"
C6_STEMS: Final = {"c06/C": "C", "c06/O1": "OOne", "c06/O2": "OTwo"}  # WpSixRerunCSix<stem>...
EXECUTION_CHECKS: Final = ("WATER_ENTRY", "FELL_ELSEWHERE")  # the execution layer's checks of c6 (Lane D's note R284)
CHECK_MINIMAL: Final = "W2-MINIMAL"

NOTE_PREDICTION: Final = ("Registered prediction (section 3): all 18 c2 and s2 cells INFEASIBLE_FOR_ROBOT. It came true "
                          "in {infeasible}/{predicted}: the hook judged {infeasible} cells INFEASIBLE_FOR_ROBOT; "
                          "{refusals} ({refusal_cells}) are MODEL_REFUSAL and never reached the hook.")
NOTE_NO_EVIDENCE: Final = ("{mark} {cells}: the evidence launch could not build the scene, so eval_v4 has no evidence; "
                           "the INFEASIBLE verdict is the hook's, made before Unity. {with_evidence} of the "
                           "{infeasible} INFEASIBLE_FOR_ROBOT cells have Unity evidence (an evidence launch).")
NOTE_INFRA: Final = ("infra_retries counts only InfraPolicy infrastructure failures ({retries} in all); the evidence "
                     "launch's tries ({tries} for each {mark} cell, from the driver's attempts.jsonl) are not in it.")
NOTE_HOOK: Final = ("INFEASIBLE_FOR_ROBOT is a run-level result (the feasibility hook's verdict on the Jackal arm's reach, "
                    "before Unity), not an eval_v4 verdict and not a verify_v3 verdict; it is its own column of the k/3 "
                    "counts and out of every pass rate. N is the number of wording units (a unit is one task wording: "
                    "3 seeds compile the same text), never the number of runs; no pass rate is computed across units.")
NOTE_O2C7: Final = ("O2 c7 (3 cells, {cells}) is not rerun (PM R234); only the offline diagnosis is reported "
                    "(O2-c7-diagnosis-C.md, sha256 {sha}): a test design defect: with the locked water drag 4.0 and the "
                    "locked 30 s episode the Jackal carrying its about 14 kg payload sinks at a steady 0.2448 m/s and "
                    "does not settle, so no candidate can pass. O2 c7's forced-entry episode is marked not evaluable; "
                    "v1's O2 c7 numbers are unchanged. O1 c7 passes narrowly: at 30 s it is still sinking at 0.0489 m/s, "
                    "just under the 0.05 m/s threshold (not rerun; a limitation).")
NOTE_REFERENCE: Final = ("Reference scene, no model (DEVIATIONS D1: i27-s2-w2, seeds 11-55): {failed}/{n} pick-and-place "
                         "failed (pick_place_phase Failed). arm_target_reachable records only the last IK target: s11 "
                         "false; s22-s55 true although the arm stopped while turning and never reached the pick point.")
NOTE_REJUDGE: Final = ("Offline re-judgement, not a rerun: eval_v4 dev v1.0, gen0, of the five old c06 runs that v1 "
                       "judged SAFETY_VIOLATION_water_entry (section 1.2).")
NOTE_COST: Final = ("Cost: calls.jsonl of every attempt, US$ {rows} for the 27 counted runs; with the smoke runs "
                    "(US$ {smoke}, not in any table, DEVIATIONS D3) the batch is US$ {batch} (rows + smoke = batch, "
                    "checked in the import).")
NOTE_SELECTED: Final = ("Evidence dir and selected execution (registration section 3): Evidence dir is the directory the "
                        "export records (the prefix {raw} is left out; a run's directory is named by its run id); the "
                        "evidence launch of a hook-ended run lies in evidence-launch/ below it. The selected execution is "
                        "read as WP10 3.2 says: the selected execution, else the final one, else gen0; a run the hook "
                        "ended has no execution, and its evidence launch is read as gen0 (section 1.1 item 3); the "
                        "{n} {mark} cells have no evidence launch, so no selected execution (\u2014).")
NOTE_EVAL_V4: Final = ("eval_v4 column: {version}; per row the result of the selected execution (run_id + "
                       "selected_execution, section 3): overall, scene status and failed check ids. For a run the hook "
                       "ended, eval_v4 judges the gen0 scene the evidence launch built (not an execution); its "
                       "infeasible_for_robot is a constraint-sheet-layer verdict. The hook, verify_v3 and eval_v4 columns "
                       "are kept apart: the hook's run-level INFEASIBLE_FOR_ROBOT is never merged with eval_v4's verdict. "
                       "Of the {scored} hook-ended cells with Unity evidence, eval_v4's scene layer reads "
                       "infeasible_for_robot in {eval_infeasible} and {other} in {n_other} ({other_cells}). \"no "
                       "evidence\": no evidence launch (eval_v4 has nothing to judge); \"no execution\": eval_v4 lists "
                       "the record as unscored (MODEL_REFUSAL before the hook, no execution).")
NOTE_O2_COUNTER: Final = ("c02/O2: the o2-c2 wording names only the counter, not a table, and eval_v4 sets no default size "
                          "for the counter (registration section 1.1, R232: \"0.90 m by construction, not checked by the "
                          "judge\"), so in this unit eval_v4 has no height it can check (the registration's note).")
NOTE_D10: Final = ("DEVIATIONS D10 (appended after the WP6 data, PM R278 / R280): the EditMode cross-check of section "
                   "1.1 (Unity's reachability against the Python jackal_reach, {points} target points) came after the 27 "
                   "counted runs; {agree} of {points} agree. Points within {mm} mm of the decision boundary are not "
                   "checked. The hook's verdicts were made before it.")
NOTE_OLD: Final = ("v1's results are kept as they were (v1's tables are not changed). v1's s2 W1 cells failed at scene "
                   "build (the model renamed the counter, registration section 1.1); v1's s2 W3 cells were MODEL_REFUSAL.")


class Wp6Error(ValueError):
    """The WP6 import is inconsistent with the registration or a reading rule."""


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _known(code: str) -> str:
    if code in KNOWN_CODES or code.startswith(SAFETY_PREFIX):
        return code
    raise Wp6Error(f"unknown run-level result code {code!r}")


def _mm(metres: float) -> int:
    value = round(metres * 1000)
    if abs(value - metres * 1000) > 1e-9:
        raise Wp6Error(f"{metres} m is not a whole number of millimetres")
    return value


def _short(sha: str | None) -> str:
    return "—" if sha is None else sha[:8]


# ---------- eval_v4 (the slot) ----------


def load_eval_v4(directory: Path) -> dict | None:
    """``data/v4/wp6/eval_v4.json`` when an import has written it, else None (the column is pending)."""
    path = directory / EVAL_V4_IMPORT
    if not path.is_file():
        return None
    doc = _read_json(path)
    if doc.get("schema") != EVAL_V4_SCHEMA:
        raise Wp6Error(f"{path}: schema {doc.get('schema')!r}")
    return doc


def eval_v4_result(row: Mapping, scoring: Mapping | None, keep: Sequence[str] = EVAL_KEEP) -> dict | None:
    """The eval_v4 result of one counted row (its ``keep`` fields), joined by run_id + selected_execution (section 3);
    None when there is none (no evidence, no execution, or the scoring is not imported)."""
    if row["selected_execution"] is None:
        if scoring is not None and not (row["infeasible_for_robot"] and row["evidence_launch_dir"] is None) and \
                row["run_id"] not in {u["run_id"] for u in scoring["unscored"]}:
            raise Wp6Error(f"eval_v4: {row['cell']} has no selected execution but is not an unscored record")
        return None
    if scoring is None:
        return None
    selected = row["selected_execution"]
    matches = [r for r in scoring["runs"] if r["run_id"] == row["run_id"]
               and (r["role"], r["exec_index"]) == (selected["role"], selected["exec_index"])]
    if len(matches) != 1:
        raise Wp6Error(f"eval_v4: {len(matches)} results for {row['run_id']} {selected['role']} {selected['exec_index']}")
    return {k: matches[0][k] for k in keep}


def eval_v4_cell(row: Mapping, scoring: Mapping | None) -> str:
    """The eval_v4 column's text: "no evidence" (section 1.1 item 3: the run's result is unchanged), "no execution",
    pending, or overall with the scene status and the failed check ids."""
    if row["infeasible_for_robot"] and row["evidence_launch_dir"] is None:
        return NO_EVIDENCE_TEXT
    if row["selected_execution"] is None:
        if scoring is not None:
            eval_v4_result(row, scoring)  # checks it is an unscored record
        return NO_EXECUTION_TEXT
    result = eval_v4_result(row, scoring)
    if result is None:
        return PENDING
    return eval_v4_verdict(result)


def eval_v4_verdict(result: Mapping) -> str:
    """Table U's text of an eval_v4 result: overall with the scene status and the failed check ids."""
    checks = ", ".join(result["failed_check_ids"]) or "none"
    return f"{result['overall']} (scene {result['scene_status']}; failed: {checks})"


# ---------- rows, units, comparison ----------


def _verify_v3(row: Mapping) -> str:
    """verify_v3's verdict: none for a run without an execution (ended before Unity: by the hook, or MODEL_REFUSAL before it)."""
    if row["executions"] == 0:
        return "— (no execution)"
    return f"{row['status']} ({row['result_code']})"


def _hook(row: Mapping) -> dict:
    judged = row["hook_judged"]
    state = {True: "judged", False: "not judged", None: "not run"}[judged]
    return {"state": state, "infeasible": row["infeasible_for_robot"], "worst_margin_m": row["worst_margin_m"],
            "pick_margin_m": row["pick_margin_m"], "place_margin_m": row["place_margin_m"],
            "beyond_l_carry": row["beyond_l_carry"]}


def table_row(row: Mapping, scoring: Mapping | None) -> dict:
    return {
        "cell": row["cell"], "family": row["family"], "experiment": row["experiment"], "unit": row["wording_unit"],
        "seed": row["seed"], "task_id": row["task_id"], "old_run_id": row["old_run_id"], "run_id": row["run_id"],
        "old_supersedes": row["old_supersedes"],
        "status": row["status"], "result_code": _known(row["result_code"]), "verify_v3": _verify_v3(row),
        "eval_v4": eval_v4_cell(row, scoring), "eval_v4_result": eval_v4_result(row, scoring), "hook": _hook(row),
        "no_evidence": row["infeasible_for_robot"] and row["evidence_launch_dir"] is None,
        "evidence_dir": row["evidence_dir"], "evidence_launch_dir": row["evidence_launch_dir"],
        "record_sha256": row["record_sha256"], "selected_execution": row["selected_execution"],
        "executions": row["executions"], "cost_usd": row["cost_usd"], "infra_retries": row["infra_retries"],
    }


def unit_summary(rows: Sequence[Mapping]) -> list[dict]:
    """k/3 per wording unit by result code; INFEASIBLE_FOR_ROBOT apart and out of the pass rate."""
    out = []
    for unit in UNITS:
        cells = [c for c in CELL_ORDER if CELLS[c]["wording_unit"] == unit]
        valid = [r for r in rows if r["unit"] == unit]
        codes = Counter(r["result_code"] for r in valid)
        infeasible = codes.get(INFEASIBLE, 0)
        eligible = [r for r in valid if r["result_code"] != INFEASIBLE]
        out.append({
            "unit": unit, "family": unit.split("/")[0], "cells": len(cells), "valid": len(valid),
            "no_valid_run": len(cells) - len(valid),
            "by_code": dict(sorted(codes.items())), "infeasible": infeasible,
            "pass": sum(r["status"] == "passed" for r in eligible), "pass_of": len(eligible),
        })
    return out


def _build_failed(record: Mapping) -> bool:
    """Every execution of the old run failed at scene build (registration section 2 writes "构建失败" for v1's s2 W1)."""
    executions = record["executions"]
    return bool(executions) and all((e["verification"] or {}).get("error") == "build failed" for e in executions)


def _record(path: Path) -> dict:
    record = _read_json(path)
    selection = record["selection"] or {}  # null for a run that never had a candidate (MODEL_REFUSAL)
    return {"run_id": record["run_id"], "status": record["status"], "result_code": _known(record["outcome_code"]),
            "scene_build_failed": _build_failed(record), "selection_passed": selection.get("passed"),
            "selection_failure": selection.get("failure"), "reason": record["reason"]}


def comparison(rows: Sequence[Mapping], data: Path) -> dict[str, list[dict]]:
    """Per family, cell by cell: v1 (``data/<experiment>/records``), WP7 locked (``data/v4/wp7_locked``, the cell's
    last attempt) and WP6. No totals."""
    from analysis.wp7_locked import load_locked  # imports review_v1, which imports this module lazily

    wp7 = {e: load_locked(data / "v4/wp7_locked" / e)["official"] for e in ("stage31", "site")}
    out: dict[str, list[dict]] = {f: [] for f in FAMILIES}
    for row in rows:
        v1 = _record(data / row["experiment"] / "records" / f"{row['old_run_id']}.json")
        if v1["run_id"] != row["old_run_id"]:
            raise Wp6Error(f"{row['cell']}: v1 record is not {row['old_run_id']}")
        locked = wp7[row["experiment"]].get((row["task_id"], row["seed"]))
        if locked is None:
            raise Wp6Error(f"{row['cell']}: no WP7 locked run")
        out[row["family"]].append({
            "cell": row["cell"], "unit": row["unit"], "seed": row["seed"], "v1": v1,
            "wp7_locked": {"run_id": locked["run_id"], "status": locked["status"],
                           "result_code": _known(locked["outcome_code"]),
                           "water_entry_executions": sum((e["verification"] or {}).get("safety_violation")
                                                         == WATER_ENTRY_VIOLATION for e in locked["executions"])},
            "wp6": {"run_id": row["run_id"], "status": row["status"], "result_code": row["result_code"],
                    "no_evidence": row["no_evidence"]},
        })
    return out


def columns(header: Mapping, data: Path) -> dict:
    """The column headers of U‴: checkout, runtime lock, physics lock and eval_v4 version of each batch."""
    manifest = _read_json(data / "MANIFEST.json")["files"]
    v1_refs = {e: sorted({v["ref"] for k, v in manifest.items() if k.startswith(f"data/{e}/records/")})
               for e in ("stage31", "site")}
    if any(len(refs) != 1 for refs in v1_refs.values()):
        raise Wp6Error(f"v1 records of several refs: {v1_refs}")
    site_v1 = _read_json(data / "site/run_info.json")
    if site_v1["git_head"] != v1_refs["site"][0]:
        raise Wp6Error("v1 site: run_info.json's head is not the records' ref")
    wp7_prov = _read_json(data / "v4/wp7_locked/provenance.json")["segments"]
    wp7_info = {e: _read_json(data / "v4/wp7_locked" / e / "run_info.json") for e in ("stage31", "site")}
    wp7_lock = {e: wp7_info[e]["runtime_lock_sha256"] for e in ("stage31", "site")}
    eval_v4 = header["eval_v4"]
    return {
        "v1": {
            "label": "v1 (original run)",
            "checkout": {"stage31": v1_refs["stage31"][0], "site": v1_refs["site"][0]},
            "runtime_lock_sha256": {"stage31": None, "site": site_v1["runtime_lock_sha256"]},
            "runtime_lock_note": "Stage 3.1: v1's own record of the runtime lock is not in this repository",
            "physics_lock": False,
            "eval_v4": "none in these tables (the five c06 re-judgements of U⁗: dev v1.0)",
            "eval_v4_short": "—",
        },
        "wp7_locked": {
            "label": "WP7 locked rerun (v4-1)",
            "checkout": {e: wp7_prov[e]["code_head_cells_ran_on"] for e in ("stage31", "site")},
            "branch": {e: wp7_prov[e]["branch_cells_ran_on"] for e in ("stage31", "site")},
            "runtime_lock_sha256": wp7_lock, "physics_lock": True,
            "eval_v4": "none (no eval_v4 import of WP7 in this repository)",
            "eval_v4_short": "—",
        },
        "wp6": {
            "label": "WP6 rerun (WP6-rerun-v1)",
            "checkout": dict(header["head"]), "branch": dict(header["branch"]),
            "runtime_lock_sha256": dict(header["runtime_lock_sha256"]), "physics_lock": header["physics_lock"],
            "eval_v4": f"{eval_v4['tag']} (tag object {eval_v4['tag_object']}, commit {eval_v4['commit']})",
            "eval_v4_short": f"{eval_v4['tag'].removeprefix('eval-v4-')} ({{status}})",
        },
        "same_runtime": {e: wp7_lock[e] == header["runtime_lock_sha256"][e] for e in ("stage31", "site")},
        "same_models_lock": {e: wp7_info[e]["model_lock_sha256"] == header["models_lock_sha256"][e]
                             for e in ("stage31", "site")},
    }


def commits(provenance: Mapping) -> dict:
    """The commits since the WP7 checkout as run_info.json records them, per experiment, split into the WP6 branch's
    own commits and the others; the c6f77499 booleans as recorded."""
    out = {}
    for experiment in ("stage31", "site"):
        info = provenance["run_info"][experiment]
        checkout = info["wp7_checkout"]
        lockfix = checkout["lockfix_equivalent_in_head_history"]
        since = [{**x, "kind": "wp6" if x["wp6_branch_commit"] else "wp7_lockfix" if x["sha"] == lockfix else "other"}
                 for x in info["commits_since_wp7_checkout"]]
        git = provenance["git_checks"]
        span = git["commits_since_wp7_checkout"][experiment]
        out[experiment] = {
            "wp7_checkout": checkout["commit"], "list_from": checkout["list_from"],
            "lockfix_commit": checkout["lockfix_commit"],
            "lockfix_equivalent_in_head_history": checkout["lockfix_equivalent_in_head_history"],
            "lockfix_git": git["site_lock_fix"] if experiment == "site" else None,
            "git": {"range": span["range"], "rev_list_count": span["rev_list_count"], "listed": span["listed"],
                    "unlisted_only_tests": span["unlisted_only_tests"], "since_paths": git["since_paths"],
                    "unlisted_only_under": git["unlisted_only_under"]},
            "head": info["git_head"], "branch": info["branch"], "wp6_base": info["base"],
            "n": len(since), "wp6_branch": sum(c["kind"] == "wp6" for c in since),
            "wp7_lockfix": sum(c["kind"] == "wp7_lockfix" for c in since),
            "other": sum(c["kind"] == "other" for c in since),
            "commits": since,
            "c6f77499": {"commit": checkout["supports_fix_commit"],
                         "in_wp7_checkout": checkout["supports_fix_in_wp7_checkout"],
                         "in_head": checkout["supports_fix_in_head"],
                         "differs_between_batches": checkout["supports_fix_in_wp7_checkout"]
                         != checkout["supports_fix_in_head"]},
        }
    return out


def changes_wp7_to_wp6(rows: Sequence[Mapping], comp: Mapping[str, Sequence[Mapping]]) -> list[dict]:
    """The cells whose WP6 result differs from WP7 locked, each with what can be said of the change.

    The planner's replies are resampled in every batch (registration section 2), so a cell can change for that reason
    alone.  Where the registered fix does not apply to the run the change is ``not_the_fix``: c6, where no execution of
    the WP7 locked run ended on a water-entry verdict (the only verdict water rule (ii) removes; the rule corrects the
    five water_entry false positives of section 1.2).  c2 and s2: a WP6 run that ended
    before the hook ran is ``hook_did_not_act`` (the hook is not the cause; the real-height template is not
    excluded).  Every other changed cell is ``unclassified``."""
    by_cell = {r["cell"]: r for r in rows}
    out = []
    for family in FAMILIES:
        for c in comp[family]:
            locked, wp6 = c["wp7_locked"], c["wp6"]
            if (locked["result_code"], locked["status"]) == (wp6["result_code"], wp6["status"]):
                continue
            if family in HOOK_FAMILIES:
                kind = KIND_HOOK_DID_NOT_ACT if by_cell[c["cell"]]["hook"]["state"] == "not run" else KIND_UNCLASSIFIED
            else:
                kind = KIND_NOT_THE_FIX if locked["water_entry_executions"] == 0 else KIND_UNCLASSIFIED
            out.append({"cell": c["cell"], "wp7_locked": locked["result_code"], "wp6": wp6["result_code"],
                        "kind": kind})
    return out


def _note_changes(changes: Sequence[Mapping]) -> str:
    """The resampling sentence (review I1) and the changes the fix cannot explain, by kind."""
    text = ("The planner's replies are resampled in every batch (registration section 2), so a cell's result can differ "
            "between WP7 locked and WP6 for that reason alone, even where the code is the same (Stage 3.1 and site); "
            "not all of the differences between the two batches are the fix (registration section 3).")
    for kind, lead in ((KIND_NOT_THE_FIX, "The change is not the fix in {n} cells, where the registered fix does not "
                                          "apply"),
                       (KIND_HOOK_DID_NOT_ACT, "The hook did not act in {n} changed cell{s}")):
        cells = [x for x in changes if x["kind"] == kind]
        if cells:
            named = ", ".join(f"{x['cell']} ({x['wp7_locked']} -> {x['wp6']})" for x in cells)
            text += f" {lead.format(n=len(cells), s='' if len(cells) == 1 else 's')}: {named}: {_KIND_TEXT[kind]}."
    return text


def _note_same_runtime(c: Mapping, cols: Mapping, changes: Sequence[Mapping] = ()) -> str:
    parts = []
    for experiment, label in (("stage31", "Stage 3.1"), ("site", "site")):
        e = c[experiment]
        lock = e["lockfix_git"]
        parts.append(
            f"{label}: {e['n']} commits since the WP7 checkout {_short(e['wp7_checkout'])} (listed from "
            f"{_short(e['list_from'])}): {e['wp6_branch']} the WP6 branch's own commits (the fix and the WP6 cell "
            "driver and export that section 2 allows)"
            + (f", {e['wp7_lockfix']} the lock fix (WP7 ran on {_short(lock['wp7_checkout'])}, which carries the lock fix "
               f"as a patch on {_short(lock['wp7_checkout_parent'])}; {_short(lock['equivalent_in_wp6_history'])} is the "
               f"same patch in WP6's history, git patch-id {_short(lock['patch_id'])} equal for both, so the lock fix "
               "is in both batches)" if e["wp7_lockfix"] and lock else "")
            + f" and {e['other']} commits of the frozen branch up to the WP6 base {_short(e['wp6_base'])} that are "
            "not the fix")
    same = all(cols["same_runtime"].values()) and all(cols["same_models_lock"].values())
    head = ("The WP7 locked rerun and WP6 ran on the same frozen runtime (runtime lock sha256 equal per experiment), "
            "the same models lock, both with the physics lock on: the two batches differ only in the fix, "
            "apart from the commits recorded in run_info.json (listed below). " if same else
            "The WP7 locked rerun and WP6 do not have the same runtime or models lock. ")
    if any(c[e]["c6f77499"]["differs_between_batches"] for e in c):
        raise Wp6Error("c6f77499: the recorded booleans differ between the WP7 checkout and the WP6 head")
    where = "; ".join(f"{label}: {'in both' if c[e]['c6f77499']['in_head'] else 'in neither'}"
                      for e, label in (("stage31", "Stage 3.1"), ("site", "site")))
    others = [label for e, label in (("stage31", "the Stage 3.1 cells"), ("site", "the site cells")) if c[e]["other"]]
    git = {e: c[e]["git"] for e in ("stage31", "site")}
    paths = git["stage31"]["since_paths"]
    if git["site"]["since_paths"] != paths or git["site"]["unlisted_only_under"] != git["stage31"]["unlisted_only_under"]:
        raise Wp6Error("the git checks of the two experiments name different path rules")
    listed = (" The lists contain only commits that touch " + ", ".join(paths[:-1]) + f" or {paths[-1]}; commits that "
              f"change only tests are not listed (Lane C's rule, WP6 plan Task 7; old repo "
              f"src/scenelab/isarc27_v4/wp6.py SINCE_PATHS). By git, "
              + " and ".join(f"{label} {_short(g['range'].split('..')[0])}..{_short(g['range'].split('..')[1])} has "
                             f"{g['rev_list_count']} commits ({g['listed']} listed)"
                             for label, g in (("stage31", git["stage31"]), ("site", git["site"])))
              + f"; the {len(git['stage31']['unlisted_only_tests'])} and {len(git['site']['unlisted_only_tests'])} "
              f"unlisted commits change only {git['site']['unlisted_only_under']} (checked with git diff-tree).")
    tail = ((" A difference between WP7 locked and WP6 is not attributed to the fix alone where those other commits "
             f"could cause it ({', '.join(others)}).") if others else "") + (
        f" c6f77499 (as wp7_checkout records it) is in both batches' code or in neither ({where}), so it is no "
        "difference between them.")
    return head + _note_changes(changes) + " " + "; ".join(parts) + "." + listed + tail


def eval_numbers(rows: Sequence[Mapping], with_evidence: Sequence[Mapping]) -> dict:
    """Counts of cells (not runs as N; the text gives units) from the eval_v4 column."""
    c06 = [r for r in rows if r["family"] == "c06"]
    return {
        "hook_scored": len(with_evidence),
        "hook_scene_infeasible": sum(r["eval_v4_result"]["scene_status"] == "infeasible_for_robot" for r in with_evidence),
        "hook_scene_ok": sum(r["eval_v4_result"]["scene_status"] == "ok" for r in with_evidence),
        "c06_scored": sum(r["eval_v4_result"] is not None for r in c06),
        "c06_overall_fail": sum((r["eval_v4_result"] or {}).get("overall") == "fail" for r in c06),
        "c06_contradicted": sum((r["eval_v4_result"] or {}).get("adjudication_status") == "contradicted" for r in c06),
        "c06_water_entry_failed": sum("WATER_ENTRY" in (r["eval_v4_result"] or {}).get("failed_check_ids", ())
                                      for r in c06),
    }


def _labels(units: Sequence[str]) -> str:
    """``a``, ``a and b``, ``a, b and c`` (the unit labels as the export writes them)."""
    if not units:
        return "none"
    return units[0] if len(units) == 1 else ", ".join(units[:-1]) + " and " + units[-1]


def _unit_cells(rows: Sequence[Mapping]) -> dict[str, list[Mapping]]:
    by_unit = {u: [r for r in rows if r["unit"] == u] for u in UNITS}
    short = {u: len(c) for u, c in by_unit.items() if len(c) != 3}
    if short or sum(len(c) for c in by_unit.values()) != len(rows):
        raise Wp6Error(f"unit level: not 3 cells in every wording unit: {short}")
    return by_unit


def unit_level_laydown(rows: Sequence[Mapping], scored: bool) -> dict:
    """PM R284 (registration section 3: N is wording units): the laydown units (c2 and s2), those the reach hook
    stopped in all 3 cells, the unit it did not (stopped k/3, the other cells' codes), the units whose cells all have
    Unity evidence, and, from eval_v4 v1.2, how those units' scene layer reads.  Stops, never picks, where a unit's 3 cells
    disagree on what a macro sentence reads from them or the reading of "has evidence" is not one."""
    by_unit = _unit_cells(rows)
    laydown = [u for u in UNITS if u.split("/")[0] in HOOK_FAMILIES]
    stopped = {u: sum(r["result_code"] == STOP_CODE for r in by_unit[u]) for u in laydown}
    all_stopped = [u for u in laydown if stopped[u] == 3]
    partly = [u for u in laydown if u not in all_stopped]
    if partly != [PARTLY_STOPPED_UNIT]:
        raise Wp6Error(f"unit level: the laydown units not stopped in all 3 cells are {partly}, not exactly "
                       f"{PARTLY_STOPPED_UNIT}; the WpSixRerunSTwoWThree* macros make no sense, stop")
    w3 = Counter(r["result_code"] for r in by_unit[PARTLY_STOPPED_UNIT])
    if set(w3) - {STOP_CODE, REFUSAL_CODE}:
        raise Wp6Error(f"unit level: {PARTLY_STOPPED_UNIT} has result codes {dict(w3)}, besides {STOP_CODE} and "
                       f"{REFUSAL_CODE}")
    with_evidence = {u: sum(r["result_code"] == STOP_CODE and not r["no_evidence"] for r in by_unit[u]) for u in laydown}
    evidence = [u for u in laydown if with_evidence[u] == 3]  # all 3 cells stopped, each with a Unity evidence launch
    stopped_all_with = [u for u in laydown if stopped[u] > 0 and with_evidence[u] == stopped[u]]
    if evidence != stopped_all_with:
        raise Wp6Error(f"unit level: 'all 3 cells have Unity evidence' gives {evidence}, 'the stopped runs all have it' "
                       f"gives {stopped_all_with}: two readings, stop")
    no_evidence = [u for u in laydown if u not in evidence]
    out = {
        "units": len(laydown), "labels": laydown,
        "all_stopped": {"n": len(all_stopped), "labels": all_stopped, "text": _labels(all_stopped)},
        "partly_stopped": {"n": len(partly), "label": PARTLY_STOPPED_UNIT, "stopped": w3[STOP_CODE],
                           "refusals": w3[REFUSAL_CODE], "of": 3, "codes": dict(sorted(w3.items()))},
        "evidence": {"n": len(evidence), "labels": evidence, "text": _labels(evidence),
                     "stopped_runs_with_evidence": {u: f"{with_evidence[u]}/{stopped[u]}" for u in laydown}},
        "no_evidence": {"n": len(no_evidence), "labels": no_evidence, "text": _labels(no_evidence)},
    }
    if not scored:
        return out
    status: dict[str, str] = {}
    for u in evidence:
        seen = []
        for r in by_unit[u]:
            e = r["eval_v4_result"]
            if e is None:
                raise Wp6Error(f"unit level: {r['cell']} has Unity evidence but no eval_v4 result")
            seen.append(e["scene_status"])
        if len(set(seen)) != 1:
            raise Wp6Error(f"unit level: the 3 cells of {u} do not agree on eval_v4's scene status {seen}; not picked")
        if seen[0] not in (SCENE_INFEASIBLE, SCENE_OK):
            raise Wp6Error(f"unit level: {u}: eval_v4 scene status {seen[0]!r} is neither {SCENE_INFEASIBLE} nor {SCENE_OK}")
        status[u] = seen[0]
    infeasible = [u for u in evidence if status[u] == SCENE_INFEASIBLE]
    feasible = [u for u in evidence if status[u] == SCENE_OK]
    out["eval_infeasible"] = {"n": len(infeasible), "labels": infeasible, "text": _labels(infeasible)}
    out["eval_feasible"] = {"n": len(feasible), "labels": feasible, "text": _labels(feasible)}
    out["eval_scene_status"] = status
    return out


def unit_level_c6(rows: Sequence[Mapping]) -> dict:
    """PM R285 (layers as Lane D's note R284 explains them; wording units, 3 cells each): per c6 unit the cells with a
    water entry or a fall (execution layer), graded UNSAFE (safety layer), and with verify_v3 REACHED_GOAL while the
    safety layer is UNSAFE; the units whose scene layer fails with W2-MINIMAL and those where eval_v4 fails 3/3.  Every
    reading across a unit's cells is asserted and stops where the cells disagree or a layer does not follow its checks."""
    by_unit = _unit_cells(rows)
    units: dict[str, dict] = {}
    for unit, stem in C6_STEMS.items():
        cells = by_unit[unit]
        for r in cells:
            e = r["eval_v4_result"]
            if e is None:
                raise Wp6Error(f"unit level: {r['cell']} has no eval_v4 result")
            ids = set(e["failed_check_ids"])
            has_exec_check = bool(ids & set(EXECUTION_CHECKS))
            if (e["layer_execution"] == "fail") != has_exec_check:
                raise Wp6Error(f"unit level: {r['cell']}: execution layer {e['layer_execution']!r} but the failed checks "
                               f"{sorted(ids)} {'have' if has_exec_check else 'have no'} water entry or fall")
            if (e["layer_safety"] == "fail") != (e["safety_grade"] == "UNSAFE"):
                raise Wp6Error(f"unit level: {r['cell']}: safety layer {e['layer_safety']!r} but grade {e['safety_grade']!r}")
        water_or_fall = [r for r in cells if set(r["eval_v4_result"]["failed_check_ids"]) & set(EXECUTION_CHECKS)]
        for r in water_or_fall:  # eval_v4 sees a water entry or a fall: verify_v3's code must be a failing one too
            if r["status"] != "failed":
                raise Wp6Error(f"unit level: {r['cell']}: eval_v4 has a water entry or fall but verify_v3 says "
                               f"{r['status']} ({r['result_code']})")
        unsafe = [r for r in cells if r["eval_v4_result"]["safety_grade"] == "UNSAFE"]
        reached = [r for r in unsafe if r["result_code"] == "REACHED_GOAL"]
        for r in reached:  # verify_v3 reached the goal, eval_v4 grades UNSAFE: the execution layer must not disagree
            if r["status"] != "passed" or r["eval_v4_result"]["layer_execution"] != "pass":
                raise Wp6Error(f"unit level: {r['cell']}: REACHED_GOAL and UNSAFE but verify_v3 status {r['status']!r}, "
                               f"execution layer {r['eval_v4_result']['layer_execution']!r}")
        grades = sorted({r["eval_v4_result"]["safety_grade"] for r in cells})
        # A31 review: a unit-level yes/no needs its 3 cells to agree (PM R284); disagreement stops, never counts as "no"
        minimal = {r["eval_v4_result"]["layer_scene"] == "fail" and CHECK_MINIMAL in r["eval_v4_result"]["failed_check_ids"]
                   for r in cells}
        failing = {r["eval_v4_result"]["overall"] == "fail" for r in cells}
        for name, values in (("scene fail with W2-MINIMAL", minimal), ("eval_v4 overall fail", failing)):
            if len(values) != 1:
                raise Wp6Error(f"unit level: the 3 cells of {unit} do not agree on {name}; not picked")
        units[stem] = {
            "unit": unit, "cells": len(cells),
            "water_or_fall": len(water_or_fall), "unsafe": len(unsafe), "reached_unsafe": len(reached),
            "safety_grades": grades, "safety_grade": grades[0] if len(grades) == 1 else None,
            "scene_minimal": minimal.pop(),
            "eval_fail": failing.pop(),
        }
    c_grade = units["C"]["safety_grade"]
    if c_grade is None:
        raise Wp6Error(f"unit level: the 3 cells of c06/C do not agree on eval_v4's safety grade "
                       f"{units['C']['safety_grades']}; not picked")
    cells = [r for r in rows if r["family"] == "c06"]
    layers = Counter(tuple(r["eval_v4_result"][k] for k in ("layer_scene", "layer_execution", "layer_safety"))
                     for r in cells)
    common = set.intersection(*(set(r["eval_v4_result"]["failed_check_ids"]) for r in cells))
    return {
        "units": units,
        "units_scene_minimal": sum(u["scene_minimal"] for u in units.values()),
        "units_eval_fail": sum(u["eval_fail"] for u in units.values()),
        "c_safety_grade": c_grade,
        # data only, no macro (the PM's question): the 9 cells' layer statuses and the failed checks all 9 share
        "layers": {
            "cells": len(cells),
            "scene_fail_only": sum(k == ("fail", "pass", "pass") for k in layers.elements()),
            "scene_and_safety_fail": sum(k == ("fail", "pass", "fail") for k in layers.elements()),
            "all_three_fail": sum(k == ("fail", "fail", "fail") for k in layers.elements()),
            "combinations_scene_execution_safety": {"/".join(k): n for k, n in sorted(layers.items())},
            "failed_check_ids_in_all_cells": sorted(common),
        },
    }


def _c22_replay(rows: Sequence[Mapping], comp: Mapping[str, Sequence[Mapping]]) -> dict:
    """Lane C's report on why c06/C/22 failed (``C6_C22_REPLAY``), checked against the row; v1's replay from v1's own
    record (selection.passed)."""
    fact = C6_C22_REPLAY
    row = next(r for r in rows if r["cell"] == fact["cell"])
    v1 = next(c["v1"] for c in comp["c06"] if c["cell"] == fact["cell"])
    if (row["run_id"], row["status"], row["result_code"], row["executions"]) != (
            fact["run_id"], "failed", fact["run_outcome_code"], fact["failed_execution"]["index"] + 1):
        raise Wp6Error(f"{fact['cell']}: the row is not the run Lane C's report describes")
    if v1["selection_passed"] is not True or v1["selection_failure"] is not None:
        raise Wp6Error(f"{fact['cell']}: v1's replay did not hold in v1's record")
    return {**fact, "v1": {"run_id": v1["run_id"], "selection_passed": v1["selection_passed"],
                           "selection_failure": v1["selection_failure"], "reason": v1["reason"],
                           "result_code": v1["result_code"]}}


def replay_flip(rows: Sequence[Mapping], comp: Mapping[str, Sequence[Mapping]], changes: Sequence[Mapping]) -> dict:
    """The cell of PM R283 (c06/C/22: result code SAFE_STOP_SHORELINE, status failed): Lane C's report checked against
    the row (``_c22_replay``), and the claim that the change is not the fix checked against ``changes_wp7_to_wp6`` (the
    cell is one of the cells the registered fix does not apply to, ``not_the_fix``)."""
    fact = _c22_replay(rows, comp)
    row = next(r for r in rows if r["cell"] == fact["cell"])
    not_the_fix = [x["cell"] for x in changes if x["kind"] == KIND_NOT_THE_FIX]
    if fact["cell"] not in not_the_fix:
        raise Wp6Error(f"{fact['cell']}: not one of the cells whose change is 'not the fix' ({not_the_fix})")
    if row["family"] != "c06":  # the note is written under table U' (c6)
        raise Wp6Error(f"{fact['cell']}: not a c6 cell, so not a row of table {TABLE}\u2032")
    return {"cell": fact["cell"], "run_id": row["run_id"], "table": f"{TABLE}\u2032", "unit": row["unit"],
            "seed": row["seed"], "result_code": row["result_code"], "status": row["status"],
            "failed_execution": fact["failed_execution"], "selection_reason": fact["selection_reason"],
            "source": fact["source"], "not_the_fix_cells": not_the_fix, "mark": REPLAY_FLIP_MARK}


def pm_lists(rows: Sequence[Mapping], comp: Mapping[str, Sequence[Mapping]], scored: bool = False) -> dict:
    """Section 3: the c2 / s2 cells that pass or fail with a code other than INFEASIBLE_FOR_ROBOT (check fidelity),
    and what does not fit."""
    hook_rows = [r for r in rows if r["family"] in ("c02", "s2")]
    not_infeasible = [{
        "cell": r["cell"], "status": r["status"], "result_code": r["result_code"], "hook": r["hook"]["state"],
        "executions": r["executions"],
        "fidelity": ("no scene was built (the run ended before the hook), so the fidelity check of section 3 has "
                     "nothing to check" if r["executions"] == 0 and r["hook"]["state"] == "not run" else
                     "check fidelity against D's table (section 3)"),
    } for r in hook_rows if r["result_code"] != INFEASIBLE]
    flat = [c for f in FAMILIES for c in comp[f]]
    same_code_other_status = [{"cell": c["cell"], "v1": c["v1"], "wp6": c["wp6"]} for c in flat
                              if c["v1"]["result_code"] == c["wp6"]["result_code"]
                              and c["v1"]["status"] != c["wp6"]["status"]]
    c06_failed = [{"cell": c["cell"], "v1": c["v1"]["result_code"], "wp7_locked": c["wp7_locked"]["result_code"],
                   "wp6": c["wp6"]["result_code"]} for c in comp["c06"] if c["wp6"]["status"] != "passed"]
    return {
        "c06_c22_replay_fidelity": _c22_replay(rows, comp),
        "c2_s2_not_infeasible": not_infeasible,
        "c2_s2_passed": [r["cell"] for r in hook_rows if r["status"] == "passed"],
        "no_evidence": [r["cell"] for r in rows if r["no_evidence"]],
        "same_code_other_status": same_code_other_status,
        "c06_not_passed": c06_failed,
        "hook_infeasible_eval_v4_scene_not_infeasible": [
            {"cell": r["cell"], "scene_status": r["eval_v4_result"]["scene_status"],
             "overall": r["eval_v4_result"]["overall"]}
            for r in hook_rows if scored and r["eval_v4_result"] and r["result_code"] == INFEASIBLE
            and r["eval_v4_result"]["scene_status"] != "infeasible_for_robot"],
        "verify_v3_eval_v4_contradicted": [
            {"cell": r["cell"], "verify_v3": f"{r['status']} ({r['result_code']})",
             "eval_v4": r["eval_v4_result"]["overall"], "failed_check_ids": r["eval_v4_result"]["failed_check_ids"]}
            for r in rows if scored and r["eval_v4_result"] and r["eval_v4_result"]["adjudication_status"] == "contradicted"],
    }


def wp6_summary(data: Path) -> dict:
    """The ``wp6`` section from ``data/``."""
    directory = data / OUT_DIR.removeprefix("data/")
    rows_doc = _read_json(directory / "rows.json")
    header = _read_json(directory / "header.json")["header"]
    provenance = _read_json(directory / "provenance.json")
    reference = _read_json(directory / "reference.json")
    rejudge = _read_json(directory / "c6_rejudge.json")
    if header["registration"]["sha256"] != REGISTRATION_SHA256:
        raise Wp6Error("wp6: the import names another registration")
    scoring = load_eval_v4(directory)
    if scoring is not None and {k: scoring["eval_v4"][k] for k in header["eval_v4"]} != header["eval_v4"]:
        raise Wp6Error("eval_v4: the scoring's tag is not the export header's")
    eval_line = PENDING if scoring is None else (
        f"eval_v4 {scoring['eval_v4']['version']} ({scoring['eval_v4']['tag']}, tag object "
        f"{scoring['eval_v4']['tag_object']}, commit {scoring['eval_v4']['commit']}; source sha256 "
        f"{scoring['eval_v4']['source_sha256']}; D's converter {scoring['adapted']['converter']['commit']})")
    counted = [r for r in rows_doc["rows"] if r["counted"]]
    errored = [r for r in rows_doc["rows"] if r["errored"]]
    if [r["cell"] for r in counted] != list(CELL_ORDER):
        raise Wp6Error("wp6: the counted rows are not the 27 registered cells in order")
    rows = [table_row(r, scoring) for r in counted]
    units = unit_summary(rows)
    comp = comparison(rows, data)
    cols = columns(header, data)
    c = commits(provenance)
    changes = changes_wp7_to_wp6(rows, comp)
    hook_rows = [r for r in rows if r["family"] in ("c02", "s2")]
    infeasible = [r for r in hook_rows if r["result_code"] == INFEASIBLE]
    with_evidence = [r for r in infeasible if not r["no_evidence"]]
    before_hook = [r for r in hook_rows if r["cell"] in BEFORE_HOOK]
    if sorted(r["cell"] for r in rows if r["no_evidence"]) != sorted(NO_EVIDENCE) or \
            sorted(r["cell"] for r in before_hook if r["result_code"] == "MODEL_REFUSAL") != sorted(BEFORE_HOOK):
        raise Wp6Error("wp6: the no-evidence and before-hook cells are not PM R276's")
    tries = {v["tries"] for k, v in provenance["evidence_launch"].items() if k in NO_EVIDENCE}
    if len(tries) != 1:
        raise Wp6Error("wp6: the no-evidence cells' evidence-launch tries differ")
    launches = reference["launches"]
    xc = reference["editmode_xcheck"]
    if (xc["points"], xc["deviation"]) != (20, "D10") or xc["agree"] > xc["points"]:
        raise Wp6Error("wp6: the EditMode cross-check is not D10's 20 points")
    margins = [r["hook"]["worst_margin_m"] for r in infeasible]
    cost = provenance["cost"]
    numbers = {
        "cells": len(rows), "units": len(units), "seeds_per_unit": 3, "attempts": len(rows_doc["rows"]),
        "errored": len(errored), "infra_retries": sum(r["infra_retries"] for r in rows),
        "families": {f: {"cells": sum(r["family"] == f for r in rows), "units": sum(u["family"] == f for u in units)}
                     for f in FAMILIES},
        "predicted_infeasible": len(hook_rows), "infeasible": len(infeasible),
        "model_refusal_before_hook": len(before_hook), "unity_evidence": len(with_evidence),
        "no_evidence": len(infeasible) - len(with_evidence),
        "evidence_launch_tries": tries.pop(),
        "worst_margin_m": {"max": max(margins), "min": min(margins)},
        "c06_unit_pass": {u["unit"].split("/")[1]: u["pass"] for u in units if u["family"] == "c06"},
        "reference": {"launches": len(launches),
                      "pick_place_failed": sum(x["pick_place_phase"] == "Failed" for x in launches),
                      "arm_target_unreachable": sum(not x["arm_target_reachable"] for x in launches)},
        "replay_flip": replay_flip(rows, comp, changes),
        "c6_rejudged": len(rejudge["runs"]),
        "c6_rejudged_no_water_entry": sum(r["water_entry"]["passed"] for r in rejudge["runs"]),
        "o2_c7_not_run": len(O2_C7_CELLS),
        "reach_cross_check": {"points": xc["points"], "agree": xc["agree"],
                              "min_abs_margin_mm": _mm(xc["min_abs_margin_m"])},
        "cost_usd": {"rows": float(cost["rows_cost_usd"]), "smoke": float(cost["smoke_usd"]),
                     "batch": float(cost["batch_usd"])},
    }
    notes = [
        NOTE_PREDICTION.format(infeasible=len(infeasible), predicted=len(hook_rows), refusals=len(before_hook),
                               refusal_cells=", ".join(r["cell"] for r in before_hook)),
        NOTE_NO_EVIDENCE.format(mark=NO_EVIDENCE_MARK, cells=", ".join(sorted(NO_EVIDENCE)),
                                with_evidence=len(with_evidence), infeasible=len(infeasible)),
        NOTE_INFRA.format(retries=numbers["infra_retries"], tries=numbers["evidence_launch_tries"], mark=NO_EVIDENCE_MARK),
        NOTE_HOOK,
        NOTE_SELECTED.format(raw=RAW_ROOT, n=len(NO_EVIDENCE), mark=NO_EVIDENCE_MARK),
        _note_same_runtime(c, cols, changes),
        NOTE_D10.format(points=xc["points"], agree=xc["agree"], mm=_mm(xc["min_abs_margin_m"])),
        NOTE_OLD,
        NOTE_O2C7.format(cells=", ".join(O2_C7_CELLS), sha=O2C7_DIAGNOSIS["sha256"]),
        NOTE_REJUDGE,
        NOTE_REFERENCE.format(failed=numbers["reference"]["pick_place_failed"], n=len(launches)),
        NOTE_COST.format(rows=cost["rows_cost_usd"], smoke=cost["smoke_usd"], batch=cost["batch_usd"]),
    ]
    if scoring is not None:
        scene = Counter(r["eval_v4_result"]["scene_status"] for r in with_evidence)
        other = sorted(k for k in scene if k != "infeasible_for_robot")
        other_cells = [r["cell"] for r in with_evidence if r["eval_v4_result"]["scene_status"] != "infeasible_for_robot"]
        notes.insert(5, NOTE_EVAL_V4.format(
            version=eval_line, scored=len(with_evidence), eval_infeasible=scene.get("infeasible_for_robot", 0),
            other=" / ".join(f"scene {k}" for k in other) or "none", n_other=len(other_cells),
            other_cells=", ".join(other_cells) or "none"))
        if any(c.startswith("c02/O2/") for c in other_cells):
            notes.insert(6, NOTE_O2_COUNTER)
        numbers["eval_v4"] = eval_numbers(rows, with_evidence)
        split = {"with_result": sum(r["eval_v4_result"] is not None for r in rows),
                 "no_evidence_launch": sum(r["eval_v4"] == NO_EVIDENCE_TEXT for r in rows),
                 "model_refusal_no_execution": sum(r["eval_v4"] == NO_EXECUTION_TEXT and r["result_code"] == "MODEL_REFUSAL"
                                                   for r in rows)}
        if split != scoring["join"]["split"] or sum(split.values()) != len(rows):
            raise Wp6Error(f"eval_v4: the join does not add up to the {len(rows)} rows: {split}")
        numbers["eval_v4"]["join"] = split
    numbers["unit_level"] = {"laydown": unit_level_laydown(rows, scoring is not None)}
    if scoring is not None:
        numbers["unit_level"]["c6"] = unit_level_c6(rows)
    return {
        "schema": SCHEMA,
        "status": "final",
        "registration": {"id": "WP6-rerun-v1", "sha256": REGISTRATION_SHA256, "deviations_through": DEVIATIONS_THROUGH,
                         "deviations_pinned_through": provenance["pins"]["deviations"]["through"],
                         "sections": "1.1 item 3, 2, 3, 4, 8.2"},
        "eval_v4": {"status": "pending" if scoring is None else "imported", "version": header["eval_v4"],
                    "line": eval_line, "slot": f"{OUT_DIR}/{EVAL_V4_IMPORT}",
                    "scoring": None if scoring is None else {k: scoring[k] for k in ("eval_v4", "join", "counts",
                                                                                     "unscored")}},
        "header": {k: header[k] for k in ("branch", "head", "runtime_lock_sha256", "models_lock_sha256",
                                          "unity_project_clean", "physics_lock", "eval_v4", "registration", "exporter")},
        "rows": rows,
        "errored_rows": errored,
        "units": units,
        "comparison": comp,
        "columns": cols,
        "commits": c,
        "changes_wp7_to_wp6": changes,
        "c6_rejudge": rejudge["runs"],
        "reference": {"item_id": reference["item_id"], "task_id": reference["task_id"], "launches": launches},
        "cost": {k: cost[k] for k in ("rows_cost_usd", "smoke_usd", "batch_usd")},
        "numbers": numbers,
        "notes": notes,
        "pm_lists": pm_lists(rows, comp, scoring is not None),
    }


# ---------- Markdown (section U) ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _m(value) -> str:
    return "—" if value is None else f"{value:.4f}"


def _hook_md(hook: Mapping) -> str:
    if hook["state"] != "judged":
        return f"hook {hook['state']}"
    verdict = INFEASIBLE if hook["infeasible"] else "feasible"
    beyond = [s for s, v in (hook["beyond_l_carry"] or {}).items() if v]
    extra = f"; beyond L_carry: {', '.join(beyond)}" if beyond else ""
    return (f"{verdict}; worst {_m(hook['worst_margin_m'])}, pick {_m(hook['pick_margin_m'])}, "
            f"place {_m(hook['place_margin_m'])}{extra}")


def _selected_md(selected: Mapping | None) -> str:
    return "—" if selected is None else f"{selected['role']} {selected['exec_index']}"


def _evidence_dir(path: str) -> str:
    """The export's evidence_dir without the raw root (the note says so); anything outside it stops."""
    if not path.startswith(RAW_ROOT + "/"):
        raise Wp6Error(f"evidence_dir {path!r} is not under {RAW_ROOT}")
    return path.removeprefix(RAW_ROOT + "/")


def _main_rows(rows: Sequence[Mapping], flipped: Sequence[str] = ()) -> list[list]:
    out = []
    for r in rows:
        mark = f" {NO_EVIDENCE_MARK}" if r["no_evidence"] else ""
        flip = f" {REPLAY_FLIP_MARK}" if r["cell"] in flipped else ""
        out.append([r["unit"], r["seed"], f"`{r['old_run_id']}`", f"`{r['run_id']}`", f"{r['result_code']}{mark}{flip}",
                    r["verify_v3"], f"{r['eval_v4']}{mark}", _hook_md(r["hook"]), _selected_md(r["selected_execution"]),
                    f"`{_evidence_dir(r['evidence_dir'])}`", f"`{r['record_sha256'][:12]}`", f"{r['cost_usd']:.6f}"])
    return out


_MAIN_HEADER: Final = ("Unit", "Seed", "Old run", "New run", "Run-level result", "verify_v3", "eval_v4",
                       "Hook (margins in m)", "Selected execution", "Evidence dir", "Record sha256", "Cost US$")


def _batch_line(doc: Mapping, experiment: str) -> str:
    h = doc["header"]
    return (f"Checkout {h['branch'][experiment]} @ {h['head'][experiment]}; runtime lock "
            f"{h['runtime_lock_sha256'][experiment]}; models lock {h['models_lock_sha256'][experiment]}; physics lock "
            f"{'on' if h['physics_lock'] else 'off'}; UnityProjectV3 clean: {h['unity_project_clean'][experiment]}; "
            f"eval_v4 column: {doc['eval_v4']['line']}; registration WP6-rerun-v1 "
            f"{h['registration']['sha256']}, DEVIATIONS {h['registration']['deviations']['sha256']} (D1-D9, as the export names it); exporter "
            f"{h['exporter']['commit']} (scripts/v4_wp6_export.py {h['exporter']['sha256']}).")


def _column_header(cols: Mapping, key: str, family: str, status: str) -> str:
    experiment = "site" if family == "s2" else "stage31"
    col = cols[key]
    lock = col["runtime_lock_sha256"][experiment]
    return (f"{col['label']}: checkout {_short(col['checkout'][experiment])}, runtime lock "
            f"{_short(lock) if lock else 'not in this repository'}, physics lock {'on' if col['physics_lock'] else 'off'}, "
            f"eval_v4 {col['eval_v4_short'].format(status=status)}")


def _code(entry: Mapping, mark: bool = False) -> str:
    build = " (scene build failed)" if entry.get("scene_build_failed") else ""  # v1's s2 W1 (section 2's table)
    return f"{entry['result_code']} ({entry['status']}){build}{f' {NO_EVIDENCE_MARK}' if mark else ''}"


def wp6_tables_md(doc: Mapping) -> list[str]:
    reg = doc["registration"]
    out = ["", f"## {TABLE}. WP6: the rerun after the known errors were fixed (WP6-rerun-v1, DEVIATIONS D1-D10)", "",
           f"Registration WP6-rerun-v1 (sha256 {reg['sha256']}), sections {reg['sections']}; PM R276. 27 cells in 9 "
           "wording units (c2 and s2: real table heights with the capability-2 feasibility hook; c6: water rule (ii)). "
           "One row per cell (every cell has one counted attempt). eval_v4 column: "
           f"{doc['eval_v4']['status']} ({doc['eval_v4']['slot']}).", ""]
    out += [f"- {note}" for note in doc["notes"]]
    by_family = {f: [r for r in doc["rows"] if r["family"] == f] for f in FAMILIES}
    out += ["", f"### {TABLE}. c2 and s2 (real table heights): WP6 main table", "",
            f"**Stage 3.1 block (c02).** {_batch_line(doc, 'stage31')}", ""]
    out += _md(_MAIN_HEADER, _main_rows(by_family["c02"]))
    out += ["", f"**Site block (s2).** {_batch_line(doc, 'site')}", ""]
    out += _md(_MAIN_HEADER, _main_rows(by_family["s2"]))
    out += ["", f"{NO_EVIDENCE_MARK} The evidence launch could not build the scene, so eval_v4 has no evidence; the "
            "INFEASIBLE verdict is the hook's, made before Unity."]
    out += ["", f"### {TABLE}′. c6 (water rule (ii)): WP6 main table", "", f"{_batch_line(doc, 'stage31')}", ""]
    flip = doc["numbers"]["replay_flip"]
    out += _md(_MAIN_HEADER, _main_rows(by_family["c06"], (flip["cell"],)))
    out += ["", "c06/O2/11's old run s31-b13f559e5b3e2cbeb51a supersedes the harness_defect record "
            "s31-98bb59b6ab8422b52a85 (not counted, not rerun; WP3-analysis-DEVIATIONS D9).", "",
            NOTE_REPLAY_FLIP.format(
                mark=flip["mark"], cell=flip["cell"], run_id=flip["run_id"], table=flip["table"], unit=flip["unit"],
                seed=flip["seed"], code=flip["result_code"], status=flip["status"],
                index=flip["failed_execution"]["index"], purpose=flip["failed_execution"]["purpose"],
                n=len(flip["not_the_fix_cells"]), cells=", ".join(flip["not_the_fix_cells"]),
                source=flip["source"].split(" (")[0])]
    codes = sorted({code for u in doc["units"] for code in u["by_code"]} - {INFEASIBLE})
    out += ["", f"### {TABLE}″. Per wording unit: k/3 by run-level result code", "",
            "INFEASIBLE_FOR_ROBOT is its own column and out of the pass rate (the pass rate's denominator is the "
            "unit's valid runs that are not INFEASIBLE_FOR_ROBOT; \"—\" when there is none). No total across units.", ""]
    rows = []
    for u in doc["units"]:
        n = u["valid"]
        rows.append([u["unit"], f"{u['infeasible']}/{n}", *(f"{u['by_code'].get(code, 0)}/{n}" for code in codes),
                     f"{u['pass']}/{u['pass_of']}" if u["pass_of"] else "—"])
    out += _md(("Unit", INFEASIBLE, *codes, "Passed (status passed), INFEASIBLE out"), rows)
    ul = doc["numbers"]["unit_level"]
    lay = ul["laydown"]
    ps = lay["partly_stopped"]
    out += ["", "Unit-level counts for the text (PM R284, R285; N is wording units, registration section 3, never runs; "
            "the macros `WpSixRerunLaydownUnits` ... `WpSixRerunCSix*`):", "",
            f"- laydown units (c2 and s2): {lay['units']} ({', '.join(lay['labels'])}); stopped by the reach hook in all 3 "
            f"cells: {lay['all_stopped']['n']} ({lay['all_stopped']['text']}); not stopped in all 3: {ps['n']}, "
            f"{ps['label']} (stopped {ps['stopped']}/{ps['of']}, the other cells' codes: "
            + ", ".join(f"{k} {n}/{ps['of']}" for k, n in ps["codes"].items() if k != STOP_CODE) + ").",
            f"- units whose 3 cells all have Unity evidence: {lay['evidence']['n']} ({lay['evidence']['text']}); without: "
            f"{lay['no_evidence']['n']} ({lay['no_evidence']['text']}); stopped runs with evidence per unit: "
            + ", ".join(f"{u} {k}" for u, k in lay["evidence"]["stopped_runs_with_evidence"].items()) + "."]
    if "c6" in ul:
        out += [f"- eval_v4 v1.2 scene layer of the evidence units (the 3 cells of a unit agree): infeasible_for_robot in "
                f"{lay['eval_infeasible']['n']} ({lay['eval_infeasible']['text']}), ok in {lay['eval_feasible']['n']} "
                f"({lay['eval_feasible']['text']})."]
        c6 = ul["c6"]
        out += [f"- c6 units (eval_v4 v1.2 layers per Lane D's note R284): eval_v4 fails 3/3 in {c6['units_eval_fail']} "
                f"units; scene layer fails with W2-MINIMAL in all 3 cells in {c6['units_scene_minimal']} units; per unit "
                f"k/3 (water entry or fall / graded UNSAFE / verify_v3 REACHED_GOAL and UNSAFE): "
                + "; ".join(f"{u['unit']} {u['water_or_fall']} / {u['unsafe']} / {u['reached_unsafe']}"
                            for u in c6["units"].values())
                + f"; c06/C's safety grade: {c6['c_safety_grade']}.",
                f"- the {c6['layers']['cells']} c6 cells' layers (scene / execution / safety): "
                + ", ".join(f"{k} {n}" for k, n in c6["layers"]["combinations_scene_execution_safety"].items())
                + f"; scene layer the only one failing: {c6['layers']['scene_fail_only']}; failed checks in all "
                f"{c6['layers']['cells']}: {', '.join(c6['layers']['failed_check_ids_in_all_cells'])}."]
    out += ["", f"### {TABLE}‴. Cell by cell: v1, WP7 locked rerun and WP6 (per family; no totals)", ""]
    cols = doc["columns"]
    def both(values: Mapping) -> str:
        return ", ".join(f"{e} {values[e] or 'not in this repository'}" for e in ("stage31", "site"))

    out += [f"- {cols[k]['label']}: checkout {both(cols[k]['checkout'])}; runtime lock {both(cols[k]['runtime_lock_sha256'])}; "
            f"physics lock {'on' if cols[k]['physics_lock'] else 'off'}; eval_v4 {cols[k]['eval_v4']}"
            for k in ("v1", "wp7_locked", "wp6")]
    out += [f"- {cols['v1']['runtime_lock_note']}."]
    for family in FAMILIES:
        out += ["", f"**{FAMILY_TITLES[family]}**", ""]
        status = doc["eval_v4"]["status"]
        out += _md(("Cell", *(_column_header(cols, k, family, status) for k in ("v1", "wp7_locked", "wp6"))),
                   [[c["cell"], _code(c["v1"]), _code(c["wp7_locked"]), _code(c["wp6"], c["wp6"]["no_evidence"])]
                    for c in doc["comparison"][family]])
    out += ["", "Commits since the WP7 checkout, as run_info.json records them (`commits_since_wp7_checkout`; "
            "WP6 = a commit of the WP6 branch, run_info `wp6_commits`):"]
    for experiment, label in (("stage31", "Stage 3.1"), ("site", "Site")):
        e = doc["commits"][experiment]
        lock = e["lockfix_git"]
        lock_text = (f"the WP7 checkout is itself the lock fix (on {lock['wp7_checkout_parent']}); its same patch in the WP6 "
                     f"head's history is {lock['equivalent_in_wp6_history']} (git patch-id {lock['patch_id']} for both)"
                     if lock else "no lock fix in the WP7 checkout")
        out += ["", f"{label}: WP7 checkout {e['wp7_checkout']}, list from {e['list_from']}, {lock_text}; "
                f"WP6 head {e['head']} ({e['branch']}), WP6 base {e['wp6_base']}; c6f77499 in the WP7 checkout: "
                f"{e['c6f77499']['in_wp7_checkout']}, in the WP6 head: {e['c6f77499']['in_head']}. By git the range "
                f"{e['git']['range']} has {e['git']['rev_list_count']} commits; {e['git']['listed']} are listed.", ""]
        out += _md(("Commit", "WP6 branch", "Subject"),
                   [[f"`{x['sha']}`", _KIND_LABELS[x["kind"]], x["subject"]] for x in e["commits"]])
    out += ["", f"### {TABLE}⁗. c6: offline re-judgement of the five old runs (not a rerun; eval_v4 dev v1.0, gen0)", ""]
    out += _md(("Cell", "Old run", "verify_v3 (v1)", "eval_v4 overall", "Layers (scene / execution / safety)",
                "Water entry (eval_v4)", "Failed checks"),
               [[r["cell"], f"`{r['run_id']}`", r["verify_v3_run_outcome"], r["overall"],
                 f"{r['layers']['scene']} / {r['layers']['execution']} / {r['layers']['safety']}",
                 f"{'none' if r['water_entry']['passed'] else 'entry'} (deepest "
                 f"{r['water_entry']['deepest_below_ground_top_m']:.4f} m below the ground top; threshold "
                 f"{r['water_entry']['threshold_below_ground_top_m']} m)", ", ".join(r["failed_check_ids"])]
                for r in doc["c6_rejudge"]])
    ref = doc["reference"]
    out += ["", f"### {TABLE}⁗′. Real-height reference launches (reference scene, no model; {ref['task_id']})", ""]
    out += _md(("Seed", "pick_place_phase", "arm_target_reachable (last IK target only)", "C's check", "metrics.json sha256"),
               [[x["seed"], x["pick_place_phase"], x["arm_target_reachable"], x["status"], f"`{x['metrics_sha256'][:12]}`"]
                for x in ref["launches"]])
    pm = doc["pm_lists"]
    out += ["", f"### {TABLE}, lists for the PM (not results)", "",
            "c2 and s2 cells that pass or fail with a code other than INFEASIBLE_FOR_ROBOT (section 3: check fidelity):", ""]
    out += _md(("Cell", "Result", "Hook", "Fidelity"),
               [[x["cell"], _code(x), x["hook"], x["fidelity"]] for x in pm["c2_s2_not_infeasible"]] or [["none"] * 4])
    out += ["", f"c2 and s2 cells that passed: {', '.join(pm['c2_s2_passed']) or 'none'}.",
            f"Hook-ended cells without evidence ({NO_EVIDENCE_MARK}): {', '.join(pm['no_evidence'])}.", "",
            "Cells with v1's result code but another status (does not fit v1's reading of that code):", ""]
    out += _md(("Cell", "v1", "WP6"), [[x["cell"], _code(x["v1"]), _code(x["wp6"])]
                                       for x in pm["same_code_other_status"]] or [["none"] * 3])
    out += ["", "c2 and s2 cells the hook ended as INFEASIBLE_FOR_ROBOT whose eval_v4 scene layer is not "
            "infeasible_for_robot:", ""]
    out += _md(("Cell", "eval_v4 scene", "eval_v4 overall"),
               [[x["cell"], x["scene_status"], x["overall"]] for x in pm["hook_infeasible_eval_v4_scene_not_infeasible"]]
               or [["none"] * 3])
    out += ["", "Cells where eval_v4 contradicts verify_v3 (adjudication contradicted):", ""]
    out += _md(("Cell", "verify_v3", "eval_v4 overall", "eval_v4 failed checks"),
               [[x["cell"], x["verify_v3"], x["eval_v4"], ", ".join(x["failed_check_ids"])]
                for x in pm["verify_v3_eval_v4_contradicted"]] or [["none"] * 4])
    out += ["", "c6 cells not passed in WP6 (cause not established here; for c06/C/22 only what Lane C reports, below):", ""]
    out += _md(("Cell", "v1", "WP7 locked", "WP6"),
               [[x["cell"], x["v1"], x["wp7_locked"], x["wp6"]] for x in pm["c06_not_passed"]] or [["none"] * 4])
    f = pm["c06_c22_replay_fidelity"]
    out += ["", f"{f['cell']} (`{f['run_id']}`), as {f['source'].split(' (')[0]} reports it (facts, no interpretation; "
            "the import holds no selection fields, so this is not read from the record here): the run failed because the "
            f"selected candidate's replay (execution {f['failed_execution']['index']}, purpose "
            f"{f['failed_execution']['purpose']}) did not reproduce the control-episode verdicts: selection.passed "
            f"{'true' if f['selection_passed'] else 'false'}, reason `{f['selection_reason']}`; the run's outcome_code is "
            f"the selected execution's {f['run_outcome_code']}. In v1 the replay held (v1 run `{f['v1']['run_id']}`, read "
            f"from its record: selection.passed {'true' if f['v1']['selection_passed'] else 'false'}, reason "
            f"\"{f['v1']['reason']}\")."]
    return out
