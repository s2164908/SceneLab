"""Adjudication layer (DESIGN 2.6): does eval_v4 confirm the old verifier's verdict on a run?

What is read of a run record (controller ruling R-T9a, the only verdict fields eval_v4 ever reads; clean room DESIGN 1.2):

* run level: `status` and `outcome_code`. the old verifier passed the run when `status == "passed"` (PM R6); `outcome_code`
  is the search-level code (BUDGET_EXHAUSTED, SAFE_STOP_CLIFF, ...), copied raw;
* per scored execution: `executions[i].verification.outcome_code`, `.control_outcome_code`, `.control_passed`, copied raw
  into `adjudication[V3_KEY]` (nothing is decided from them).

Nothing else of `verification` is read (`FORBIDDEN_VERIFICATION_KEYS`; a guard test plants a record whose other fields
raise when touched). `read_verdict` goes through `_RECORD_FIELDS` / `_EXECUTION_FIELDS` only.

Which execution the old verifier's run-level verdict is about: the record's selected execution, or, when nothing was selected,
its last executed hazard candidate (role `final`, which is the gen0 execution of a one-candidate record). Only that
execution is adjudicated; every other scored execution (a gen0 that is not it) is `unconfirmable` with that reason (the
record carries no per-execution pass/fail that R-T9a lets eval_v4 read).

Status (DESIGN 2.6, compared at run level, R-T9a: record status against eval_v4 `overall`):
  confirmed      overall is pass and status is "passed", or overall is fail and status is not "passed"; the signature is
                 "absent_legacy" (DESIGN 2.7 is out of scope in v1.x) and cross_evidence is "absent", neither of which
                 blocks confirmation. A correctly identified infeasible run (DESIGN 2.3.3, counted separately,
                 overall n/a) whose record claims INFEASIBLE_FOR_ROBOT is confirmed, reason "pipeline INFEASIBLE claim
                 agreed";
  contradicted   the two disagree; `disagreement` lists, layer by layer, where eval_v4's verdict comes from (the failed
                 layers and their failed check ids, or the layers that pass when the old verifier failed the run);
  unconfirmable  overall is n/a (evidence missing or not built, a layer not evaluable), or the execution is not the one
                 the run-level verdict is about.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from eval_v4.jsonio import loads_strict

PASSED_STATUS = "passed"  # PM R6
INFEASIBLE_CODE = "INFEASIBLE_FOR_ROBOT"  # the pipeline's run-level claim (DESIGN 2.3.3)
_RECORD_FIELDS = ("status", "outcome_code")
_EXECUTION_FIELDS = ("outcome_code", "control_outcome_code", "control_passed")
FIELDS_READ = tuple(f"record.{k}" for k in _RECORD_FIELDS) + tuple(
    f"executions[i].verification.{k}" for k in _EXECUTION_FIELDS)
FORBIDDEN_VERIFICATION_KEYS = ("predicates", "metrics", "safety_violation", "error", "compile_fidelity")
V3_KEY = "verify_v3"  # the DESIGN 2.2 output key (adjudication.<key>); the only place this name is written
SOURCE = "controller ruling R-T9a (fields read); PM R6 (pass = status \"passed\"); DESIGN 2.6"
LAYER_KEYS = ("scene", "execution", "safety")


@dataclass(frozen=True)
class Verdict:
    """the old verifier's verdict on one run, as far as R-T9a lets eval_v4 read it."""

    run_status: object
    run_outcome: object
    executions: Mapping[int, Mapping] = field(default_factory=dict)  # index -> the three raw execution fields
    verdict_index: int | None = None  # the execution the run-level verdict is about

    @property
    def passed(self) -> bool:
        return self.run_status == PASSED_STATUS

    @property
    def declared_infeasible(self) -> bool:
        return self.run_outcome == INFEASIBLE_CODE


def _get(node: object, key: str):
    """node[key] for a mapping, else None; never iterates the mapping (only the named key is touched)."""
    if not isinstance(node, Mapping):
        return None
    try:
        return node[key]
    except KeyError:
        return None


def verdict_from_record(raw: Mapping, indices: Sequence[int], verdict_index: int | None) -> Verdict:
    """The verdict fields of a parsed record: run status and outcome, and for each execution in `indices` the three
    raw verification fields. Reads `raw["executions"][i]["verification"][k]` for the R-T9a keys only."""
    executions = _get(raw, "executions")
    out: dict[int, dict] = {}
    for i in indices:
        item = executions[i] if isinstance(executions, Sequence) and 0 <= i < len(executions) else None
        verification = _get(item, "verification")
        out[i] = {k: _get(verification, k) for k in _EXECUTION_FIELDS}
    return Verdict(_get(raw, "status"), _get(raw, "outcome_code"), out, verdict_index)


def read_verdict(record_path: Path | str, indices: Sequence[int], verdict_index: int | None) -> Verdict:
    raw = loads_strict(Path(record_path).read_bytes())
    return verdict_from_record(raw, indices, verdict_index)


def _layer_reason(result: Mapping, layer: str) -> str:
    block = {"scene": result["scene"], "execution": result["execution_layer"], "safety": result["safety"]}[layer]
    return str(block.get("reason") or block.get("status") or "")


def _fail_detail(result: Mapping, layer: str) -> str:
    """What eval_v4's failing layer says: the scene status, the execution outcome code, the safety grade."""
    if layer == "scene":
        return str(result["scene"]["status"])
    if layer == "execution":
        return str(result["execution_layer"].get("outcome_code") or result["execution_layer"]["status"])
    return f"grade {result['safety'].get('grade')}, pass_binary {result['safety'].get('pass_binary')}"


def _derived_failures(result: Mapping) -> set[str]:
    """The failed safety task rules an execution verdict was derived from (runner, ruling R-T9b)."""
    rows = ((result["execution_layer"].get("derived_from") or {}).get("rules")) or ()
    return {r["check_id"] for r in rows if r.get("passed") is False}


def adjudicate(result: Mapping, verdict: Verdict, *, index: int) -> dict:
    """The `adjudication` block of one result (see the module docstring). `result` must already carry `layers` and
    `overall` (runner)."""
    raw = verdict.executions.get(index, {k: None for k in _EXECUTION_FIELDS})
    v3 = {
        "run_status": verdict.run_status, "run_outcome": verdict.run_outcome, "passed": verdict.passed,
        "execution_outcome": raw.get("outcome_code"), "control_outcome": raw.get("control_outcome_code"),
        "control_passed": raw.get("control_passed"), "verdict_execution_index": verdict.verdict_index,
        "fields_read": list(FIELDS_READ), "source": SOURCE,
    }
    overall = result["overall"]
    eval_passed = {"pass": True, "fail": False}.get(overall)
    layers = result["layers"]
    disagreement: list[dict] = []
    reason = None
    if verdict.verdict_index != index:
        status = "unconfirmable"
        reason = (f"the old verifier's run-level verdict is about execution {verdict.verdict_index}, not this one"
                  if verdict.verdict_index is not None else "the record has no execution its verdict is about")
    elif (result.get("summary") or {}).get("counted_separately") and verdict.declared_infeasible:
        status = "confirmed"  # DESIGN 2.3.3 / 2.6: correctly identified infeasible, counted separately (overall n/a)
        reason = "pipeline INFEASIBLE claim agreed"
    elif eval_passed is None:
        status = "unconfirmable"
        missing = [f"{k}: {_layer_reason(result, k)}" for k in LAYER_KEYS if layers[k] == "n/a"]
        reason = "eval_v4 overall is n/a" + (f" ({'; '.join(missing)})" if missing else "")
    elif eval_passed == verdict.passed:
        status = "confirmed"
    else:
        status = "contradicted"
        if verdict.passed:  # eval_v4 fails what the old verifier passed: the failed layers and their checks
            for layer in LAYER_KEYS:
                if layers[layer] == "fail":
                    disagreement.append({
                        "layer": layer, "eval_v4": "fail", "old_verifier": verdict.run_status,
                        "failed_checks": sorted({f["check_id"] for f in result["failed_checks"] if f["layer"] == layer}
                                                | (_derived_failures(result) if layer == "execution" else set())),
                        "detail": _fail_detail(result, layer)})
        else:  # eval_v4 passes what the old verifier failed
            for layer in LAYER_KEYS:
                if layers[layer] == "pass":
                    disagreement.append({"layer": layer, "eval_v4": "pass", "old_verifier": verdict.run_status,
                                         "old_verifier_outcome": verdict.run_outcome,
                                         "execution_outcome": raw.get("outcome_code"), "failed_checks": []})
    return {
        "status": status, "reason": reason, V3_KEY: v3, "eval_v4_passed": eval_passed,
        "disagreement": disagreement,
        "integrity": {"signature": "absent_legacy"},
        "cross_evidence": {"status": "absent", "source": None},
        "blind_review": None,
    }


def describe(verdict: Verdict) -> str:
    """One line for logs and the disagreement report."""
    return json.dumps({"status": verdict.run_status, "outcome_code": verdict.run_outcome}, sort_keys=True)
