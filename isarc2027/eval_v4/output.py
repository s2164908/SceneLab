"""The per-run output document (eval_v4/run/v1), every layer starting as not evaluated."""

import json
from collections.abc import Mapping
from pathlib import Path

from eval_v4 import __version__
from eval_v4.source import source_sha256

SCHEMA = "eval_v4/run/v1"
# gen0: the first candidate's execution. selected: the execution the record's selection names. final: the last
# executed hazard candidate of a record with no selection (never called selected). reference_controller: later.
ROLES = ("gen0", "selected", "final", "reference_controller")
LAYERS = {"scene": "scene", "execution_layer": "execution"}


def new_run_result(*, run_id: str, task_id: str, experiment: str, execution: Mapping,
                   inputs_sha256: Mapping[str, str], inputs_sensitivity: Mapping | None = None) -> dict:
    """A fresh eval_v4/run/v1 document with every layer 'not evaluated'.

    `inputs_sensitivity` is the `sensitivity_of` object of a derived threshold file (sensitivity runs only). A
    primary run, and a sensitivity run at the registered file, pass None and the document has no such field at all,
    so their bytes are identical (WP2-sensitivity-v1 section 4.4)."""
    role, index = execution.get("role"), execution.get("index")
    if role not in ROLES:
        raise ValueError(f"execution.role must be one of {ROLES}, got {role!r}")
    if not isinstance(index, int) or isinstance(index, bool) or index < 0:
        raise ValueError(f"execution.index must be a non-negative int, got {index!r}")
    result = {
        "schema": SCHEMA,
        "eval_v4_version": __version__,
        "eval_v4_source_sha256": source_sha256(),
        "run_id": run_id,
        "task_id": task_id,
        "experiment": experiment,
        "execution": {
            "index": index,
            "role": role,
            "evidence_dir": execution.get("evidence_dir"),
            "evidence_sha256": dict(execution.get("evidence_sha256") or {}),
        },
        "inputs_sha256": dict(inputs_sha256),
        "scene": {"status": "not_evaluable", "checks": [], "faithfulness": None, "infeasible": None},
        "execution_layer": {"status": "not_evaluable", "outcome_code": None, "checks": [], "events": []},
        "safety": {
            "grade": "n/a", "pass": None, "pass_binary": None, "behavior_observed": None,
            "behavior_expected": None, "failed_rules": [], "metrics": {},
        },
        "layers": {"scene": "n/a", "execution": "n/a", "safety": "n/a"},
        "overall": "n/a",
        "failed_checks": [],
        "adjudication": None,
        "summary": {},
    }
    if inputs_sensitivity is not None:
        result["inputs_sensitivity"] = dict(inputs_sensitivity)
    return result


def add_check(result: dict, layer: str, *, check_id: str, subject: str, value: object,
              threshold: object, unit: str | None, passed: bool, source: str) -> dict:
    """Append a check to result[layer]['checks']; a failed one is also listed in failed_checks."""
    if layer not in LAYERS:
        raise ValueError(f"layer must be one of {sorted(LAYERS)}, got {layer!r}")
    if not isinstance(source, str) or not source.strip():
        raise ValueError(f"check {check_id!r}: source must be a non-empty string")
    check = {
        "check_id": check_id, "subject": subject, "value": value, "threshold": threshold,
        "unit": unit, "passed": passed, "source": source,
    }
    result[layer]["checks"].append(check)
    if passed is False:
        result["failed_checks"].append({
            "check_id": check_id, "layer": LAYERS[layer], "value": value, "threshold": threshold,
        })
    return check


def write_result(result: dict, out_dir: Path) -> Path:
    """Write <run_id>__<role>__<index>.json under out_dir; never overwrite."""
    run_id = result["run_id"]
    if not run_id or run_id.startswith(".") or "/" in run_id or "\\" in run_id:
        raise ValueError(f"run_id {run_id!r} cannot be used as a file name")
    execution = result["execution"]
    path = Path(out_dir) / f"{run_id}__{execution['role']}__{execution['index']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path
