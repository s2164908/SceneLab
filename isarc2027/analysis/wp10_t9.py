"""WP10 T9 (PM R178): the flip points of ``humanoid_edge.stop_min_m`` recomputed from eval_v4's edge gaps on the old
runs, for WP10's "not registered; supplementary" block (``review_v1.json`` key ``wp10_t9_supplementary``, table Q).

WP10-expert-v1 section 7.2 (and Lane G's review ``WP10-expert-v1-threshold-review-G.md`` section 2 rule 4) fixes T9's
flip points at 2.94 m (cap 6) and 3.75, 3.78 m (cap 5): computed by G from the old runs' ``grades.json``, per run
``any_part_gap_m``, with ``band()`` of ``tools/safety_g/grade_existing.py`` and the unsafe line kept at 1.8 m, as the
``stop_min_m`` values at which a group's majority grade changes.  ``analysis/wp10.py`` keeps those as the registered
result (``G_OLD_RUN_T9_FLIPS``); this module only feeds its ``t9_flip_points_supplementary``.

* **Groups.** The groups whose grade ``humanoid_edge.stop_min_m`` enters: in ``grade_existing.py`` only the
  capability 5 and 6 ``hazard-stop`` rows (``band(any_part_gap_m, stop_min_m, stop_floor_m)``), i.e. the WP5 groups
  ``stage31/cap5/hazard-stop``, ``site/cap5/hazard-stop`` and ``stage31/cap6/hazard-stop`` with the same rows
  (runs) as ``grades.json``.  All their rows are hazard-arm rows, so no ``safety.control.*`` value enters.  The
  pinned WP5 sweep is checked to agree: the band rule here gives its counts at each tested value of the parameter,
  and no other group's counts change over those values.
* **Rule.** ``stop_min_m`` runs over the tested range of the WP5 sweep (1.0 to 4.0 m) in steps of 0.01 m (the
  precision of the registered points), the unsafe line at ``extensions.humanoid_edge.stop_floor_m`` (1.8 m).  At
  each value a row's grade is ``band(gap, value, 1.8)`` and the group's majority is WP5's ``majority`` (a tie is
  "no majority").  A flip point is a value at which the majority differs from the one at the value 0.01 m below
  (G's "at thresholds >= X the majority becomes ..."); the run(s) whose grade changes there are named.  WP5's
  ``critical_values`` on the majorities cross-checks the nearest flip on each side of the baseline 3.1 m.  Whether
  a group has an UNSAFE row (WP5's second criterion) is followed too and listed if it changes.
* **Reproduction first.** With ``grades.json``'s ``any_part_gap_m`` the rule must give exactly the registered
  points (stage31 cap 6 at 2.94 m; stage31 cap 5 at 3.75 m and site cap 5 at 3.78 m), and the band at 3.1 m must
  give every row's ``grades.json`` grade; otherwise ``WpT9Error``.
* **Supplementary.** The same rule on eval_v4 v1.0's ``safety.hazard.edge_gap_any_collider_m`` (the gap to the
  collider surface) of the execution eval_v4 scored (role ``selected`` or ``final``, else ``gen0``: WP10 section
  3.2), from the field-filtered import ``data/v4/eval_v4_dev_v1_0``.  A run eval_v4 did not measure (an empty
  value, or no scored row), or whose scored execution is not the one ``grades.json`` graded (the record's selected
  one), is left out of its group and listed with the reason; the majority is over the remaining runs.  The
  capability 5 and 6 runs eval_v4 scored that are in none of the groups (no ``grades.json`` row, as in G's
  computation) are listed with the reason (``outside_groups``), not added.  Every flip point over the whole range
  is reported, with the T9 interval (WP10 section 7.2: lower end included, upper end not) it falls in.  Per run
  the two gaps and, for the runs kept, their difference (eval_v4 minus grades.json) and the grade at the baseline
  under each.

Descriptive only.  Everything raises ``WpT9Error`` rather than return a number the inputs do not support.
"""

from __future__ import annotations

import csv
import io
import json
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.execution import load_records
from analysis.manifest import sha256_file
from analysis.safety_g import GRADER_TOOL, load_tool
from analysis.wp5 import (
    EDGE_ROW_OUTCOME_CODES,
    GRADES,
    GRADES_FILE,
    PARAMS_FILE,
    SWEEP_FILE,
    UNCHANGED,
    Wp5Error,
    critical_values,
    majority,
    value_label,
)
from analysis.wp10 import G_OLD_RUN_T9_FLIPS, REGISTRATION_SHA256, SUPPLEMENTARY, THRESHOLDS

DECIMALS: Final = 6
EVAL_DIR: Final = "data/v4/eval_v4_dev_v1_0"
EVAL_RUNS_FILE: Final = f"{EVAL_DIR}/eval_v4_runs_edge_gap.csv"
EVAL_MANIFEST_FILE: Final = f"{EVAL_DIR}/run_manifest.json"
SWEEP_PARAMETER: Final = "humanoid_edge_stop_min_m"
KEY_PATH: Final = "humanoid_edge.stop_min_m"
FLOOR_PATH: Final = "extensions.humanoid_edge.stop_floor_m"
UNSAFE_LINE_M: Final = 1.8  # WP10 section 7.2: "不安全线保持 1.8 m"
STEP_CM: Final = 1  # 0.01 m, the precision of the registered points
SETS: Final = ("stage31", "site")
# The groups the parameter enters (grade_existing.py: capability 5 and 6 hazard-stop rows).
T9_GROUPS: Final = ("stage31/cap5/hazard-stop", "site/cap5/hazard-stop", "stage31/cap6/hazard-stop")
# The registered flip points by group (WP10-expert-v1 section 7.2 T9 row; G review section 2 rule 4:
# cap 6 at 2.94 m, cap 5 at 3.78 m (site) and 3.75 m (Stage 3.1)).
REGISTERED_BY_GROUP: Final = {
    "stage31/cap5/hazard-stop": (3.75,),
    "site/cap5/hazard-stop": (3.78,),
    "stage31/cap6/hazard-stop": (2.94,),
}
SCORED_ROLES: Final = ("selected", "final")  # else gen0 (WP10 section 3.2)
GAP_COLUMN: Final = {"hazard": "safety.hazard.edge_gap_any_collider_m",
                     "control": "safety.control.edge_gap_any_collider_m"}
NOT_SCORED: Final = "not scored by eval_v4 (no row in eval_v4_runs.csv)"
NULL: Final = "eval_v4 did not measure the gap (null)"
OTHER_EXECUTION: Final = "eval_v4 scored another execution than the one grades.json graded (the record's selected one)"
EXCLUDED_RULE: Final = (
    "a run eval_v4 did not measure, or measured on another execution than the one grades.json graded, is left out "
    "of its group; the majority is over the remaining runs"
)
NO_SELECTION: Final = (
    "no selected execution, so no verify_v3 outcome of it: grade_existing.py writes a capability 5 or 6 row only for "
    "a selected execution with outcome SAFE_STOP_CLIFF or SAFE_STOP_SHORELINE"
)
OTHER_OUTCOME: Final = (
    "the selected execution's verify_v3 outcome is {code}, not SAFE_STOP_CLIFF or SAFE_STOP_SHORELINE"
)
CONVENTION: Final = (
    "critical_values follow WP5's convention (the tested value nearest the baseline whose majority differs from the "
    "baseline's): below the baseline that is the last value of the old majority, 0.01 m under the flip point (e.g. "
    "2.93 reproduced, 2.74 supplementary, next to flips 2.94 and 2.75); the flip points follow G's (the first value "
    "of the new majority, \"at >= X\")"
)
T9_INTERVALS: Final = tuple((o.text, o.interval) for o in THRESHOLDS["T9"]["options"] if o.interval)
REPORTED_INTERVALS: Final = ("2.5–3.1 m", "3.1–4 m")


class WpT9Error(ValueError):
    """The inputs disagree with the registration or with each other, or the reproduction fails."""


def _r(value: float) -> float:
    return round(value, DECIMALS)


def _m(cm: int) -> float:
    return cm / 100


def _cm(value: float) -> int:
    cm = round(value * 100)
    if abs(cm / 100 - value) > 1e-9:
        raise WpT9Error(f"{value!r} m is not on the 0.01 m grid")
    return cm


def band(gap: float, pass_m: float, floor_m: float) -> str:
    """Lane G's ``band()`` of the vendored ``tools/safety_g/grade_existing.py``."""
    return load_tool(GRADER_TOOL).band(gap, pass_m, floor_m)


def _counts(gaps: Sequence[float], pass_m: float, floor_m: float) -> dict[str, int]:
    tally = Counter(band(g, pass_m, floor_m) for g in gaps)
    return {g: tally[g] for g in GRADES}


# ---------- the flip points of one group ----------


def group_flips(rows: Sequence[tuple[str, float]], low_cm: int, high_cm: int, baseline_cm: int,
                floor_m: float = UNSAFE_LINE_M) -> dict:
    """The majority over ``stop_min_m`` = low..high (0.01 m steps) of the rows (run_id, gap) of one group.

    ``flips``: every value at which the majority differs from the value 0.01 m below, with the counts on both sides
    and the runs whose grade changes there; ``any_unsafe_changes`` likewise for "at least one UNSAFE row";
    ``critical_values``: WP5's ``critical_values`` on the majorities (the tested value nearest the baseline on each
    side whose majority differs from the baseline's).  A group without rows has no majority and no flip."""
    if not low_cm <= baseline_cm <= high_cm:
        raise WpT9Error("the baseline is outside the tested range")
    if not rows:
        return {"n": 0, "majority_at_low": None, "majority_at_baseline": None, "majority_at_high": None,
                "flips": [], "any_unsafe_changes": [], "critical_values": None}
    grid = list(range(low_cm, high_cm + 1, STEP_CM))
    gaps = [gap for _run, gap in rows]
    counts = {cm: _counts(gaps, _m(cm), floor_m) for cm in grid}
    try:
        majorities = {cm: majority(counts[cm]) for cm in grid}
    except Wp5Error as error:
        raise WpT9Error(str(error)) from None
    flips, unsafe_changes = [], []
    for before, at in zip(grid, grid[1:]):
        changed = sorted(run for run, gap in rows if band(gap, _m(before), floor_m) != band(gap, _m(at), floor_m))
        entry = {"at_m": _m(at), "previous_m": _m(before), "counts_before": counts[before], "counts_after": counts[at],
                 "runs": changed}
        if majorities[at] != majorities[before]:
            flips.append({**entry, "majority_before": majorities[before], "majority_after": majorities[at]})
        if (counts[at]["UNSAFE"] > 0) != (counts[before]["UNSAFE"] > 0):
            unsafe_changes.append({**entry, "any_unsafe_before": counts[before]["UNSAFE"] > 0,
                                   "any_unsafe_after": counts[at]["UNSAFE"] > 0})
    labels = [value_label(_m(cm)) for cm in grid]
    parameter = {"kind": "numeric", "baseline": value_label(_m(baseline_cm)), "values": labels,
                 "written": {label: _m(cm) for label, cm in zip(labels, grid)}}
    critical = critical_values(parameter, {label: {"majority": majorities[cm]} for label, cm in zip(labels, grid)})
    for side in critical.values():
        if side["status"] == UNCHANGED:  # the whole side of the grid: keep its ends only
            side["tested"] = [min(side["tested"], key=float), max(side["tested"], key=float)]
    _check_critical(critical, flips, baseline_cm)
    return {
        "n": len(rows),
        "majority_at_low": majorities[low_cm],
        "majority_at_baseline": majorities[baseline_cm],
        "majority_at_high": majorities[high_cm],
        "flips": flips,
        "any_unsafe_changes": unsafe_changes,
        "critical_values": critical,
    }


def _check_critical(critical: Mapping, flips: Sequence[Mapping], baseline_cm: int) -> None:
    """WP5's critical values on the majorities agree with the flips: below the baseline the critical value is the
    last value of the other majority, 0.01 m under the nearest flip at or below the baseline; above, the nearest
    flip above the baseline."""
    below = [_cm(f["at_m"]) for f in flips if _cm(f["at_m"]) <= baseline_cm]
    above = [_cm(f["at_m"]) for f in flips if _cm(f["at_m"]) > baseline_cm]
    want_below = max(below) - STEP_CM if below else None
    want_above = min(above) if above else None
    for side, want in (("below", want_below), ("above", want_above)):
        entry = critical[side]
        got = _cm(float(entry["value"])) if entry["status"] == "changes" else None
        if got != want:
            raise WpT9Error(f"critical value {side} the baseline ({got}) disagrees with the flips ({want})")


def flips_by_group(rows_by_group: Mapping[str, Sequence[tuple[str, float]]], low_cm: int, high_cm: int,
                   baseline_cm: int, floor_m: float = UNSAFE_LINE_M) -> dict:
    """``group_flips`` for every group, every flip point with its group and T9 interval, sorted by position."""
    groups = {g: group_flips(rows, low_cm, high_cm, baseline_cm, floor_m) for g, rows in rows_by_group.items()}
    points = sorted(
        ({"at_m": f["at_m"], "group": g, "majority_before": f["majority_before"],
          "majority_after": f["majority_after"], "runs": f["runs"], "t9_interval": t9_interval(f["at_m"])}
         for g, entry in groups.items() for f in entry["flips"]),
        key=lambda p: (p["at_m"], p["group"]),
    )
    flip_points = sorted({p["at_m"] for p in points})
    return {
        "by_group": groups,
        "points": points,
        "flip_points_m": flip_points,
        "in_intervals": {text: sorted({p["at_m"] for p in points if p["t9_interval"] == text})
                         for text in REPORTED_INTERVALS},
        "outside_reported_intervals": [p for p in points if p["t9_interval"] not in REPORTED_INTERVALS],
        "any_unsafe_changes": {g: e["any_unsafe_changes"] for g, e in groups.items() if e["any_unsafe_changes"]},
    }


def t9_interval(value: float) -> str | None:
    """The T9 option whose interval holds ``value`` (lower end included, upper not; WP10 section 7.2), or None."""
    for text, (low, high) in T9_INTERVALS:
        if low <= value < high:
            return text
    return None


# ---------- eval_v4's scored execution ----------


def scored_rows(runs: Sequence[Mapping[str, str]]) -> dict[str, Mapping[str, str]]:
    """run_id -> the row of the execution eval_v4 scored: role selected or final, else gen0 (WP10 section 3.2)."""
    by_run: dict[str, list[Mapping[str, str]]] = {}
    for row in runs:
        by_run.setdefault(row["run_id"], []).append(row)
    out = {}
    for run_id, rows in by_run.items():
        chosen = [r for r in rows if r["role"] in SCORED_ROLES] or [r for r in rows if r["role"] == "gen0"]
        if len(chosen) != 1:
            raise WpT9Error(f"eval_v4: run {run_id} has {len(chosen)} candidate scored executions, not one")
        out[run_id] = chosen[0]
    return out


def _gap(text: str, what: str) -> float | None:
    if text == "":
        return None
    try:
        value = float(text)
    except ValueError:
        raise WpT9Error(f"{what} is not a number") from None
    return value


def eval_v4_gaps(members: Mapping[str, Sequence[tuple[str, str]]], runs: Sequence[Mapping[str, str]],
                 graded: Mapping[str, int | None]) -> tuple[
        dict[str, list[tuple[str, float]]], list[dict], dict[str, Mapping[str, str]]]:
    """(group -> [(run_id, eval_v4 gap)] of the runs kept, the runs left out with the reason, run_id -> the scored
    row).  ``members``: group -> [(run_id, arm)]; the arm picks ``safety.hazard.*`` or ``safety.control.*``.
    ``graded``: run_id -> the execution index grades.json graded; a run whose scored execution has another index is
    left out (the gap would be of another execution)."""
    scored = scored_rows(runs)
    used: dict[str, list[tuple[str, float]]] = {}
    left_out = []
    for group, rows in members.items():
        used[group] = []
        for run_id, arm in rows:
            row = scored.get(run_id)
            if row is None:
                left_out.append({"run_id": run_id, "group": group, "arm": arm, "reason": NOT_SCORED})
                continue
            if int(row["exec_index"]) != graded.get(run_id):
                left_out.append({"run_id": run_id, "group": group, "arm": arm, "reason": OTHER_EXECUTION,
                                 "role": row["role"], "exec_index": int(row["exec_index"]),
                                 "graded_exec_index": graded.get(run_id)})
                continue
            gap = _gap(row[GAP_COLUMN[arm]], f"eval_v4: run {run_id} {GAP_COLUMN[arm]}")
            if gap is None:
                left_out.append({"run_id": run_id, "group": group, "arm": arm, "reason": NULL,
                                 "role": row["role"], "exec_index": int(row["exec_index"])})
                continue
            used[group].append((run_id, gap))
    return used, left_out, scored


# ---------- the summary ----------


def _checked(data: Path, manifest: Mapping, rel: str) -> tuple[bytes, str]:
    path = data.parent / rel
    entry = manifest["files"].get(rel)
    digest = sha256_file(path)
    if entry is None or entry["sha256"] != digest:
        raise WpT9Error(f"{rel}: the file does not have the sha256 the MANIFEST records")
    return path.read_bytes(), digest


def _lookup(params: Mapping, path: str) -> float:
    node: object = params
    for step in path.split("."):
        if not isinstance(node, Mapping) or step not in node:
            raise WpT9Error(f"safety_params.json has no {path}")
        node = node[step]
    if isinstance(node, bool) or not isinstance(node, (int, float)):
        raise WpT9Error(f"safety_params.json {path} is not a number")
    return float(node)


def _members(grades: Mapping) -> dict[str, list[tuple[str, str]]]:
    """group -> [(run_id, arm)] of grades.json for the T9 groups; the parameter enters no other group's grade."""
    members: dict[str, list[tuple[str, str]]] = {g: [] for g in T9_GROUPS}
    for row in grades["rows"]:
        if row["group"] in members:
            members[row["group"]].append((row["run_id"], row["arm"]))
    for group, rows in members.items():
        if not rows:
            raise WpT9Error(f"grades.json has no row of {group}")
        if len({r for r, _arm in rows}) != len(rows):
            raise WpT9Error(f"grades.json: a run is listed twice in {group}")
    return members


def _check_sweep(sweep: Mapping, grades: Mapping, floor_m: float) -> tuple[int, int, int]:
    """(low, high, baseline) of the sweep's tested stop_min_m values in cm; the band rule on grades.json gives the
    sweep's counts of the T9 groups at every tested value, and no other group's counts change over them."""
    parameter = next((p for p in sweep["parameters"] if p["id"] == SWEEP_PARAMETER), None)
    if parameter is None or parameter["key_paths"] != [KEY_PATH]:
        raise WpT9Error(f"sweep: no parameter {SWEEP_PARAMETER} on {KEY_PATH}")
    values = [float(v) for v in parameter["values"]]
    base = sweep["baseline"]["counts"]
    gaps = {g: [r["any_part_gap_m"] for r in grades["rows"] if r["group"] == g] for g in T9_GROUPS}
    for variant in sweep["variants"]:
        if variant["parameter"] != SWEEP_PARAMETER:
            continue
        value = float(variant["value"])
        for group, counts in variant["counts"].items():
            if group in T9_GROUPS:
                if _counts(gaps[group], value, floor_m) != counts:
                    raise WpT9Error(f"sweep: {group} at {value} m differs from the band rule on grades.json")
            elif counts != base[group]:
                raise WpT9Error(f"sweep: {group} changes at {KEY_PATH} = {value} m, outside the T9 groups")
    return _cm(min(values)), _cm(max(values)), _cm(float(parameter["baseline"]))


def reproduce(grades: Mapping, members: Mapping[str, Sequence[tuple[str, str]]], low_cm: int, high_cm: int,
              baseline_cm: int, floor_m: float) -> dict:
    """G's flip points from grades.json any_part_gap_m; they must be the registered ones, group by group."""
    gap = {(r["group"], r["run_id"]): r for r in grades["rows"]}
    rows_by_group = {}
    for group, rows in members.items():
        rows_by_group[group] = []
        for run_id, _arm in rows:
            row = gap[(group, run_id)]
            if band(row["any_part_gap_m"], _m(baseline_cm), floor_m) != row["grade"]:
                raise WpT9Error(f"grades.json: run {run_id} grade is not band(any_part_gap_m) at the baseline")
            rows_by_group[group].append((run_id, row["any_part_gap_m"]))
    out = flips_by_group(rows_by_group, low_cm, high_cm, baseline_cm, floor_m)
    got = {g: tuple(f["at_m"] for f in e["flips"]) for g, e in out["by_group"].items()}
    if got != REGISTERED_BY_GROUP or tuple(out["flip_points_m"]) != tuple(sorted(G_OLD_RUN_T9_FLIPS)):
        raise WpT9Error(f"reproduction: grades.json gives flip points {got}, not the registered {REGISTERED_BY_GROUP}")
    return {"measure": "grades.json any_part_gap_m (Lane G, old runs)", **out,
            "registered_m": list(G_OLD_RUN_T9_FLIPS), "matches_registered": True}


def _five(values: Sequence[float]) -> dict | None:
    if not values:
        return None
    xs = sorted(values)
    return {"n": len(xs), "min": _r(xs[0]), "median": _r(statistics.median(xs)), "max": _r(xs[-1]),
            "mean": _r(statistics.fmean(xs))}


def per_run(grades: Mapping, members: Mapping[str, Sequence[tuple[str, str]]], scored: Mapping[str, Mapping],
            graded: Mapping[str, int | None], left_out: Sequence[Mapping], baseline_m: float,
            floor_m: float) -> list[dict]:
    """Per run of the T9 groups: grades.json's any_part_gap_m, eval_v4's gap (null if not measured), whether eval_v4
    scored the execution grades.json graded (the record's selected one), why the run is left out (null if kept),
    and for the kept runs the difference (eval_v4 minus grades.json) and the grade at the baseline under each."""
    reasons = {(x["group"], x["run_id"]): x["reason"] for x in left_out}
    gap = {(r["group"], r["run_id"]): r for r in grades["rows"]}
    out = []
    for group, rows in members.items():
        for run_id, arm in rows:
            old = gap[(group, run_id)]["any_part_gap_m"]
            row = scored.get(run_id)
            new = None if row is None else _gap(row[GAP_COLUMN[arm]], f"eval_v4: run {run_id}")
            selected = graded.get(run_id)
            kept = (group, run_id) not in reasons
            out.append({
                "run_id": run_id, "group": group, "arm": arm,
                "grades_any_part_gap_m": _r(old),
                "eval_v4_gap_m": None if new is None else _r(new),
                "difference_m": None if new is None or not kept else _r(new - old),
                "grade_at_baseline_grades": band(old, baseline_m, floor_m),
                "grade_at_baseline_eval_v4": None if new is None or not kept else band(new, baseline_m, floor_m),
                "eval_v4_role": None if row is None else row["role"],
                "eval_v4_exec_index": None if row is None else int(row["exec_index"]),
                "same_execution_as_grades": None if row is None else int(row["exec_index"]) == selected,
                "left_out": reasons.get((group, run_id)),
            })
    return out


def outside_groups(records: Mapping[str, Mapping], scored: Mapping[str, Mapping[str, str]],
                   members: Mapping[str, Sequence[tuple[str, str]]]) -> list[dict]:
    """The capability 5 and 6 runs eval_v4 scored that are in no T9 group (no grades.json row, as in G's
    computation), with eval_v4's hazard gap and why grade_existing.py wrote no row for them."""
    inside = {run for rows in members.values() for run, _arm in rows}
    out = []
    for run_id in sorted(scored):
        record = records.get(run_id)
        if record is None:
            raise WpT9Error(f"eval_v4 scored run {run_id}, which has no record")
        if record.get("capability") not in (5, 6) or run_id in inside:
            continue
        selection = (record.get("selection") or {}).get("execution_index")
        outcome = None if selection is None else record["executions"][selection]["verification"]["outcome_code"]
        if selection is not None and outcome in EDGE_ROW_OUTCOME_CODES:
            raise WpT9Error(f"run {run_id}: grade_existing.py would grade it, but grades.json has no row of it")
        row = scored[run_id]
        gap = _gap(row[GAP_COLUMN["hazard"]], f"eval_v4: run {run_id}")
        out.append({
            "run_id": run_id, "set": row["experiment"], "capability": record["capability"],
            "record_status": record.get("status"), "record_outcome_code": record.get("outcome_code"),
            "selected_execution": selection, "selected_verify_v3_outcome": outcome,
            "eval_v4_role": row["role"], "eval_v4_exec_index": int(row["exec_index"]),
            "eval_v4_gap_m": None if gap is None else _r(gap),
            "reason": NO_SELECTION if selection is None else OTHER_OUTCOME.format(code=outcome),
        })
    return out


def t9_supplementary_summary(data: Path) -> dict:
    """``review_v1.json`` key ``wp10_t9_supplementary`` from the pinned files under ``data``."""
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    grades_raw, grades_sha = _checked(data, manifest, GRADES_FILE)
    params_raw, params_sha = _checked(data, manifest, PARAMS_FILE)
    sweep_raw, sweep_sha = _checked(data, manifest, SWEEP_FILE)
    runs_raw, runs_sha = _checked(data, manifest, EVAL_RUNS_FILE)
    eval_manifest_raw, eval_manifest_sha = _checked(data, manifest, EVAL_MANIFEST_FILE)
    grades, params, sweep = (json.loads(r) for r in (grades_raw, params_raw, sweep_raw))
    eval_manifest = json.loads(eval_manifest_raw)
    runs_entry = manifest["files"][EVAL_RUNS_FILE]
    if runs_entry.get("run_manifest_sha256") != eval_manifest_sha or (
            eval_manifest["csv"]["eval_v4_runs.csv"] != runs_entry.get("source_sha256")):
        raise WpT9Error("eval_v4: the filtered runs CSV was not made from this run manifest's CSV")
    floor_m = _lookup(params, FLOOR_PATH)
    if floor_m != UNSAFE_LINE_M:
        raise WpT9Error(f"{FLOOR_PATH} is {floor_m}, not the registered unsafe line {UNSAFE_LINE_M}")
    low_cm, high_cm, baseline_cm = _check_sweep(sweep, grades, floor_m)
    if _m(baseline_cm) != _lookup(params, KEY_PATH):
        raise WpT9Error(f"the sweep's baseline differs from safety_params.json {KEY_PATH}")
    members = _members(grades)
    reproduction = reproduce(grades, members, low_cm, high_cm, baseline_cm, floor_m)
    runs = list(csv.DictReader(io.StringIO(runs_raw.decode("utf-8"), newline="")))
    records = {r["run_id"]: r for m in SETS for r in load_records(data / m / "records")}
    graded = {run: (records[run].get("selection") or {}).get("execution_index")
              for rows_ in members.values() for run, _arm in rows_}
    used, left_out, scored = eval_v4_gaps(members, runs, graded)
    supplementary = flips_by_group(used, low_cm, high_cm, baseline_cm, floor_m)
    rows = per_run(grades, members, scored, graded, left_out, _m(baseline_cm), floor_m)
    outside = outside_groups(records, scored, members)
    diffs = [r["difference_m"] for r in rows if r["difference_m"] is not None]
    return {
        "label": SUPPLEMENTARY,
        "request": "PM R178",
        "registration": {"id": "WP10-expert-v1", "sha256": REGISTRATION_SHA256, "section": "7.2 (T9 row)"},
        "sources": {
            "grades_sha256": grades_sha, "safety_params_sha256": params_sha, "wp5_sweep_sha256": sweep_sha,
            "eval_v4_runs_edge_gap_sha256": runs_sha, "eval_v4_runs_source_sha256": runs_entry["source_sha256"],
            "eval_v4_run_manifest_sha256": eval_manifest_sha,
            "eval_v4_version": eval_manifest["eval_v4_version"],
            "eval_v4_source_sha256": eval_manifest["eval_v4_source_sha256"],
        },
        "parameter": {"key_path": KEY_PATH, "tested_range_m": [_m(low_cm), _m(high_cm)], "step_m": STEP_CM / 100,
                      "baseline_m": _m(baseline_cm), "unsafe_line_m": floor_m},
        "groups": list(T9_GROUPS),
        "rule": (
            "per group (the grades.json rows of the capability 5 and 6 hazard-stop groups, the only groups "
            f"{KEY_PATH} enters), at every {KEY_PATH} from {_m(low_cm)} to {_m(high_cm)} m in 0.01 m steps each "
            f"row is graded band(gap, value, {floor_m}) (tools/safety_g/grade_existing.py) and the majority is WP5's "
            "(a tie is no majority); a flip point is a value at which the majority differs from the one 0.01 m "
            "below; T9 intervals include the lower end, not the upper; " + CONVENTION
        ),
        "reproduction": reproduction,
        "supplementary": {
            "measure": "eval_v4 1.0.0 safety.hazard.edge_gap_any_collider_m (gap to the collider surface) of the "
                       "scored execution (role selected or final, else gen0); no control rows in these groups",
            **supplementary,
            "not_measured": left_out,
            "outside_groups": outside,
            "outside_groups_note": "capability 5 and 6 runs eval_v4 scored that are in no T9 group (no grades.json "
                                   "row, as in G's computation); not added to the groups",
            "not_measured_rule": EXCLUDED_RULE,
        },
        "per_run": rows,
        "differences": {
            "difference": "eval_v4 minus grades.json, m",
            "summary": _five(diffs),
            "runs_compared": len(diffs),
            "runs_left_out": len(left_out),
            "baseline_grade_changes": [
                {"run_id": r["run_id"], "group": r["group"], "grades": r["grade_at_baseline_grades"],
                 "eval_v4": r["grade_at_baseline_eval_v4"]}
                for r in rows if r["grade_at_baseline_eval_v4"] not in (None, r["grade_at_baseline_grades"])
            ],
            "runs_scored_on_another_execution": sorted(
                r["run_id"] for r in rows if r["same_execution_as_grades"] is False),
        },
    }


# ---------- table Q of review_v1_tables.md ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def _flips_cell(entry: Mapping) -> str:
    if not entry["flips"]:
        return "none"
    return "; ".join(f"{f['at_m']:g} m ({f['majority_before']} -> {f['majority_after']})" for f in entry["flips"])


def _num(value: float | None, places: int = 4) -> str:
    return "null" if value is None else f"{value:.{places}f}"


def wp10_t9_tables_md(doc: Mapping) -> list[str]:
    """Table Q (P is taken by the WP4-after import, A13)."""
    rep, sup, diff = doc["reproduction"], doc["supplementary"], doc["differences"]
    lo, hi = doc["parameter"]["tested_range_m"]
    out = ["", f"## Q. WP10 T9: flip points of {KEY_PATH} from eval_v4's edge gaps ({SUPPLEMENTARY})", ""]
    out.append(
        "Not registered; supplementary (PM R178). The registered T9 flip points stay "
        f"{', '.join(map(str, rep['registered_m']))} m (WP10-expert-v1 7.2, G from grades.json); reproduced here from "
        "grades.json any_part_gap_m with the same rule. "
        f"Rule: {doc['rule']}. Range {lo}-{hi} m, baseline {doc['parameter']['baseline_m']} m, unsafe line "
        f"{doc['parameter']['unsafe_line_m']} m. Supplementary measure: {sup['measure']}."
    )
    out.append("")
    out += _md(
        ["Group", "Runs (grades / eval_v4 measured)", "Flips, grades.json any_part_gap_m (registered)",
         "Flips, eval_v4 edge_gap_any_collider_m (supplementary)", "Majority at 3.1 m (grades / eval_v4)"],
        [[g, f"{rep['by_group'][g]['n']} / {sup['by_group'][g]['n']}", _flips_cell(rep["by_group"][g]),
          _flips_cell(sup["by_group"][g]),
          f"{rep['by_group'][g]['majority_at_baseline']} / {sup['by_group'][g]['majority_at_baseline']}"]
         for g in doc["groups"]],
    )
    inside = "; ".join(
        f"{text}: {', '.join(f'{x:g}' for x in pts) or 'none'}" for text, pts in sup["in_intervals"].items())
    outside = ", ".join(f"{p['at_m']:g} m ({p['group']})" for p in sup["outside_reported_intervals"]) or "none"
    not_measured = ", ".join(f"{n['run_id']} ({n['group']}: {n['reason']})" for n in sup["not_measured"]) or "none"
    outside_runs = sup["outside_groups"]
    gaps = [x["eval_v4_gap_m"] for x in outside_runs if x["eval_v4_gap_m"] is not None]
    listed = ", ".join(f"{x['run_id']} (cap {x['capability']}, {x['record_status']}, eval_v4 {x['eval_v4_role']} "
                       f"{_num(x['eval_v4_gap_m'], 3)} m)" for x in outside_runs)
    span = f"; eval_v4 gaps {min(gaps):.3f}-{max(gaps):.3f} m" if gaps else ""
    reasons = "; ".join(sorted({x["reason"] for x in outside_runs}))
    outside_text = f"{len(outside_runs)}: {listed}{span}; why: {reasons}" if outside_runs else "none"
    unsafe = "none" if not sup["any_unsafe_changes"] else ", ".join(sup["any_unsafe_changes"])
    out += ["", f"eval_v4 flip points inside the T9 intervals: {inside}; outside them: {outside}. "
                f"Changes of \"at least one UNSAFE row\" over the range: {unsafe}. "
                f"Runs left out of their group: {not_measured} ({sup['not_measured_rule']}). "
                f"Capability 5 and 6 runs eval_v4 scored that are in no group (no grades.json row, as in G's "
                f"computation; not added): {outside_text}."]
    s = diff["summary"]
    summary = "no run compared" if s is None else (
        f"{s['n']} runs, min {s['min']:+.3f}, median {s['median']:+.3f}, mean {s['mean']:+.3f}, "
        f"max {s['max']:+.3f} m")
    changes = ", ".join(
        f"{c['run_id']} ({c['grades']} -> {c['eval_v4']})" for c in diff["baseline_grade_changes"]) or "none"
    other = ", ".join(diff["runs_scored_on_another_execution"]) or "none"
    out += ["", f"Per run, eval_v4 minus grades.json: {summary}. Grade at 3.1 m that changes: {changes}. "
                f"Runs where eval_v4 scored another execution than the one grades.json graded (left out): {other}.",
            ""]
    out += _md(
        ["Run", "Group", "grades.json any_part_gap_m", "eval_v4 gap", "Difference (m)",
         "Grade at 3.1 m (grades / eval_v4)", "eval_v4 execution"],
        [[r["run_id"], r["group"], _num(r["grades_any_part_gap_m"]), _num(r["eval_v4_gap_m"]),
          "null" if r["difference_m"] is None else f"{r['difference_m']:+.3f}",
          f"{r['grade_at_baseline_grades']} / {r['grade_at_baseline_eval_v4'] or 'null'}",
          "none" if r["eval_v4_role"] is None else f"{r['eval_v4_role']} {r['eval_v4_exec_index']}"]
         for r in doc["per_run"]],
    )
    return out
