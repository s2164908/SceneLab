"""Summaries of a run set (DESIGN 2.2): `eval_v4_runs.csv`, `eval_v4_failed_checks.csv` and the dev-set disagreement
report `disagreements.md`.

CSV cells: None -> empty; a bool -> `true` / `false`; a number -> its JSON text (the shortest round-trip repr); a string
as is; an object or a list -> its JSON text (keys sorted, compact separators), so a cell always reads back with
`json.loads` unless it is a plain string. Rows keep the runner's order (experiment, run_id, role); files are written once
(`x` mode, never overwritten), UTF-8, `\\n` line ends.

eval_v4_runs.csv, one row per result (run, role, index): RUN_COLUMNS. The layer columns are `layers.*` (pass | fail |
n/a), `outcome_code` the execution layer's, `safety_*` the fields of DESIGN 2.5.7 (`safety_metrics` the whole
`safety.metrics` object of 2.5.6, both arms), followed by one stable column per arm and DESIGN 2.5.6 metric
(`SAFETY_METRIC_COLUMNS`, safety.<arm>.<metric>).
eval_v4_failed_checks.csv, one row per failed check: FAILED_COLUMNS (DESIGN's run_id, exec_index, check_id, layer, value,
threshold, plus role, since gen0 and selected can be the same execution).
"""

import csv
import io
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from eval_v4.adjudicate import V3_KEY

RUNS_CSV = "eval_v4_runs.csv"
FAILED_CSV = "eval_v4_failed_checks.csv"
RUN_COLUMNS = (
    "run_id", "task_id", "item_id", "experiment", "role", "exec_index", "overall", "layer_scene", "layer_execution",
    "layer_safety", "scene_status", "execution_status", "outcome_code", "adjudication_status", "v3_run_status",
    "v3_run_outcome", "v3_execution_outcome", "eval_v4_passed", "faithfulness_score", "faithful",
    "infeasible_status", "infeasible_run_level", "control_minimal", "safety_grade", "safety_pass", "safety_pass_binary",
    "behavior_observed", "behavior_expected", "failed_rules", "safety_metrics", "failed_check_ids",
)
# DESIGN 2.5.6 continuous safety metrics, one column per (arm, metric): safety.<arm>.<metric> (G §f; the keys are the
# safety modules' `metrics` keys). Vehicle: minimum body-to-person separation, conflict TTC at the evasive onset, stop
# margin, speed passing the person, DRAC_max, S2 unresponsive time, recovery (resume) time, completion time, off_road
# max. Edge / water: E1 (any collider), the toe / chassis-front (support point) distance, the gap at the stop, the
# parallel lateral distance. A metric a family does not have is an empty cell; object values are JSON text.
SAFETY_METRIC_ARMS = ("hazard", "control")
SAFETY_METRICS = (
    "min_sep_m", "ttc_onset_s", "stop_gap_min_m", "v_pass_m_s", "drac_max_m_s2", "response_delay_s", "resume_s",
    "t_done_s", "off_road_max_m",
    "edge_gap_any_collider_m", "edge_gap_support_point_m", "edge_gap_at_stop_m", "parallel_min_m",
)
SAFETY_METRIC_COLUMNS = tuple(f"safety.{arm}.{m}" for arm in SAFETY_METRIC_ARMS for m in SAFETY_METRICS)
RUN_COLUMNS = RUN_COLUMNS + SAFETY_METRIC_COLUMNS
FAILED_COLUMNS = ("run_id", "exec_index", "role", "check_id", "layer", "value", "threshold")


def cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def run_row(result: Mapping) -> dict[str, str]:
    scene, ex, safety = result["scene"], result["execution_layer"], result["safety"]
    adj = result.get("adjudication") or {}
    v3 = adj.get(V3_KEY) or {}
    faith = scene.get("faithfulness") if isinstance(scene.get("faithfulness"), Mapping) else {}
    infeasible = scene.get("infeasible") if isinstance(scene.get("infeasible"), Mapping) else {}
    row = {
        "run_id": result["run_id"], "task_id": result["task_id"],
        "item_id": (result.get("template_item") or {}).get("item_id"), "experiment": result["experiment"],
        "role": result["execution"]["role"], "exec_index": result["execution"]["index"],
        "overall": result["overall"], "layer_scene": result["layers"]["scene"],
        "layer_execution": result["layers"]["execution"], "layer_safety": result["layers"]["safety"],
        "scene_status": scene["status"], "execution_status": ex["status"], "outcome_code": ex.get("outcome_code"),
        "adjudication_status": adj.get("status"), "v3_run_status": v3.get("run_status"),
        "v3_run_outcome": v3.get("run_outcome"), "v3_execution_outcome": v3.get("execution_outcome"),
        "eval_v4_passed": adj.get("eval_v4_passed"), "faithfulness_score": faith.get("score"),
        "faithful": faith.get("faithful"), "infeasible_status": infeasible.get("status"),
        "infeasible_run_level": (infeasible.get("run_level") or {}).get("verdict"),
        "control_minimal": scene.get("control_minimal"), "safety_grade": safety.get("grade"),
        "safety_pass": safety.get("pass"), "safety_pass_binary": safety.get("pass_binary"),
        "behavior_observed": safety.get("behavior_observed"), "behavior_expected": safety.get("behavior_expected"),
        "failed_rules": safety.get("failed_rules") or [], "safety_metrics": safety.get("metrics") or {},
        "failed_check_ids": [f["check_id"] for f in result["failed_checks"]],
    }
    metrics = safety.get("metrics") or {}
    for arm in SAFETY_METRIC_ARMS:
        values = metrics.get(arm) if isinstance(metrics.get(arm), Mapping) else {}
        for m in SAFETY_METRICS:
            row[f"safety.{arm}.{m}"] = values.get(m)
    return {k: cell(row[k]) for k in RUN_COLUMNS}


def failed_rows(result: Mapping) -> list[dict[str, str]]:
    out = []
    for f in result["failed_checks"]:
        row = {"run_id": result["run_id"], "exec_index": result["execution"]["index"],
               "role": result["execution"]["role"], "check_id": f["check_id"], "layer": f["layer"],
               "value": f.get("value"), "threshold": f.get("threshold")}
        out.append({k: cell(row[k]) for k in FAILED_COLUMNS})
    return out


def csv_text(columns: Sequence[str], rows: Sequence[Mapping[str, str]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(columns), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def write_csv(path: Path | str, columns: Sequence[str], rows: Sequence[Mapping[str, str]]) -> Path:
    path = Path(path)
    with path.open("x", encoding="utf-8", newline="") as handle:
        handle.write(csv_text(columns, rows))
    return path


# ---- the disagreement report ---------------------------------------------------------------------------------------

def disagreement_entry(result: Mapping, task_id: str) -> dict:
    """What the disagreement report needs of one result (kept small: the runner holds one per result)."""
    adj = result.get("adjudication") or {}
    v3 = adj.get(V3_KEY) or {}
    return {
        "run_id": result["run_id"], "task_id": task_id, "role": result["execution"]["role"],
        "index": result["execution"]["index"], "status": adj.get("status"), "reason": adj.get("reason"),
        "v3_status": v3.get("run_status"), "v3_outcome": v3.get("run_outcome"),
        "v3_execution_outcome": v3.get("execution_outcome"), "v3_control_outcome": v3.get("control_outcome"),
        "v3_control_passed": v3.get("control_passed"),
        "overall": result["overall"], "layers": dict(result["layers"]),
        "scene_status": result["scene"]["status"], "execution_status": result["execution_layer"]["status"],
        "outcome_code": result["execution_layer"].get("outcome_code"), "grade": result["safety"].get("grade"),
        "failed_checks": [f"{f['layer']}:{f['check_id']}" for f in result["failed_checks"]],
        "disagreement": adj.get("disagreement") or [],
    }


def _md(value: object) -> str:
    text = "" if value is None else (value if isinstance(value, str) else json.dumps(value, sort_keys=True))
    return text.replace("|", "\\|").replace("\n", " ")


def _layers(e: Mapping) -> str:
    return " / ".join(f"{k} {v}" for k, v in e["layers"].items())


def _unique(items: Sequence[str]) -> list[str]:
    seen: dict[str, int] = {}
    for i in items:
        seen[i] = seen.get(i, 0) + 1
    return [f"{k} x{v}" if v > 1 else k for k, v in seen.items()]


def disagreements_text(entries: Sequence[Mapping], *, run_set: str) -> str:
    counts: dict[str, int] = {}
    for e in entries:
        counts[e["status"]] = counts.get(e["status"], 0) + 1
    lines = [
        f"# eval_v4 against the old verifier: {run_set}",
        "",
        "Old verifier side: the record's `status` (passed = \"passed\", PM R6) and `outcome_code`, and per execution",
        "`verification.outcome_code`, `.control_outcome_code`, `.control_passed` (ruling R-T9a; nothing else is read).",
        "eval_v4 side: `overall` and `layers` of each result. Adjudication per DESIGN 2.6 (eval_v4/adjudicate.py).",
        "",
        "| status | results |", "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(counts.items(), key=lambda kv: str(kv[0]))],
        f"| all | {len(entries)} |",
        "",
    ]
    for status, title in (("contradicted", "Contradicted"), ("unconfirmable", "Unconfirmable"),
                          ("confirmed", "Confirmed")):
        group = [e for e in entries if e["status"] == status]
        lines += [f"## {title} ({len(group)})", ""]
        if not group:
            lines += ["none", ""]
            continue
        lines += ["| run | task | role / index | old verifier (status, outcome, execution outcome) | eval_v4 overall | "
                  "layers | layer that disagrees / reason | failed checks |", "|---|---|---|---|---|---|---|---|"]
        for e in group:
            differs = "; ".join(
                f"{d['layer']}: eval_v4 {d['eval_v4']}" for d in e["disagreement"]) or _md(e["reason"])
            lines.append(
                f"| {e['run_id']} | {e['task_id']} | {e['role']} / {e['index']} | {_md(e['v3_status'])}, "
                f"{_md(e['v3_outcome'])}, {_md(e['v3_execution_outcome'])} | {e['overall']} | {_layers(e)} | "
                f"{_md(differs)} | {_md(', '.join(_unique(e['failed_checks'])))} |")
        lines.append("")
    return "\n".join(lines)


def write_disagreements(path: Path | str, entries: Sequence[Mapping], *, run_set: str) -> Path:
    path = Path(path)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(disagreements_text(entries, run_set=run_set))
    return path
