"""Lane B's second batch of paper macros (A24): the section ``paper_batch2`` of ``data/derived/review_v1.json`` and a
short section of ``review_v1_tables.md``.  The macros are in ``analysis/paper_numbers.py`` (V4-A24 block); nothing here
is typed by hand into the paper.  Descriptive: no test, no interval.

A macro whose number is already a field of a review section reads that field directly (the V4-A24 block of
``paper_numbers.py``); this module holds the numbers that need a count, a minimum or a maximum over the data, each
checked against the sections it is taken from, so that a reading that would differ stops (``PaperBatch2Error``) instead
of being picked:

* **WP1 operators** (``data/v4/wp1_batch1/wp1_operators.json``, ground truth ``wrong`` / ``equivalent``): the
  registered counts (the operators file as registered) and the scored counts (without the 8 operators that are not
  applicable, WP3 deviation D3, all of them ``wrong``).  The scored counts equal the verify_v3 operator rows of
  ``wp1_batch1`` (20 W and 6 C operators).
* **WP7** (``wp7_audit``, ``wp7_rollback``): the audited runs whose net change includes a physics parameter, and the
  rollback conditions whose reading is "change necessary", all and without the optional condition R4.
* **Edge origin bias** (PM R178): per run, the old record's ``min_collider_clearance_m`` (the verifier's field of the old
  runs, on the selected execution) minus eval_v4 v1.0's ``safety.hazard.edge_gap_any_collider_m`` (the gap to the
  collider surface) of the same execution, on the old capability 5 runs of A22's slab-edge groups (Stage 3.1
  capability 5 and site s5, 18 runs); minimum, maximum and median, pooled and per group.  Every run's difference is
  checked against Table Q (``wp10_t9_supplementary``), which holds the same join (eval_v4 minus ``grades.json``).
* **WP8 frozen part** (``wp8_frozen``): the highest tested speed (the bound of v*_contact and v*_safe: ">= 10 m/s"), the
  runs outside the conflict window (N2's constants, the registered split; the two sensitivity splits of the start
  geometry beside it).
* **WP8-v2** (``wp8v2``): per adhesion and per version (contact; TTC*_safe for SAFE; for SAFE or SAFE_MARGINAL) the
  smallest and largest boundary level over the speeds, the main reading (the measured window; the nominal window gives
  the same boundaries in every series, checked).  A boundary is a level ``x``: ``side`` ``upper`` when ``x`` is the upper
  end of the interval (lower, x] that holds the boundary (or the only bound, "<= x"), ``lower`` when the boundary was
  not reached inside the tested range, so that ``x`` is the highest tested level and the boundary lies above it
  ("> x").  The controller-failure runs by window (primary and nominal reading) and the contacts with no in-corridor
  ray hit (DEVIATIONS D7) are the WP8-v2 analysis's own counts, not recomputed.  A27: per adhesion and version the
  smallest and largest failure gap (section 4.3 (e): TTC*_contact - TTC_phys; TTC*_safe - TTC_env for both grade
  sets) over the speeds, from the analysis's own ``gaps`` (the set-value version, as the boundary macros take the set
  level; the measured-end version beside it, flagged where it differs at two decimals), with the same ``side``; the sweep's runs and the
  runs whose wording's speed is not the commanded speed (the wording limitation's counts, OUTLINE limitation 16).
* **Off the carriageway only by rule S7** (A31, PM; Lane E's note ``C1-haulroad-grades-E.md``): of the old capability 8
  hazard runs of the two groups ``site/cap8/SAFE_STOP_PROTECTED_ACTOR`` and ``stage31/cap8/SAFE_STOP_PROTECTED_ACTOR``
  (table F, rows of ``data/safety_v1/grades.json``), those graded UNSAFE whose UNSAFE-making failed rules are exactly
  ``S7_OFF_CARRIAGEWAY``.  Which rules make a run UNSAFE is read from ``tools/safety_g/grade_existing.py`` (``reasons_u``
  against ``reasons_m``: S2, S5 hard braking and S6 only lower a run to SAFE_MARGINAL) and checked against the grade of
  every one of the 52 vehicle rows.  These runs must be a subset of the runs behind ``OffCarriagewayRuns`` (else
  ``PaperBatch2Error``).
* **WP8-v2 predictions** (A31; registration section 4.3 with 2.3): per prediction (the first, ray geometry; the second,
  the step simulation of the latch-gap rule, registered for four series only) the series whose prediction lies below,
  within or above the measured TTC*_contact interval, over all series of the prediction and per adhesion; the primary
  reading counted, the nominal one beside it (the two are compared, a difference is listed).  Descriptive, no test.
* **WP17 registered runs** (A27; A35, PM R319): the 63 registered and the 21 s2 runs (W4-W10) that D3 cut are
  WP17-wordings DEVIATIONS D3's text, pinned by prefix through D3 as ``analysis/wp17_eval_v4.py`` pins it, and checked
  against the 42 runs of table N; D4 withdrew the cut and the 21 s2 runs were run (table W, review key ``wp17_s2``): the
  cut count is checked against them.
* **WP10 design constants** (A33, PM R289; ``wp10_design``): the three numbers the registration WP10-expert-v1 section 3.3
  states (scene pages, distinct scenes, the cap on disagreement samples), taken from the pinned registration text (its
  sha256 pinned from ``registration/SHA256SUMS``) like the WP17 registration counts; a test compares them with the file
  where it is mounted.  Registration counts only: no sampler output and no key is read, so nothing here says how many
  samples were drawn.
* **WP5 templates, control arms** (A33, PM R289; ``wp5_control_arms``, table S): per template the control arms, those
  graded SAFE, those SAFE and observed CONTINUE where CONTINUE is expected, those in the confusion matrix and observed
  STOP where CONTINUE is expected, and the pairs left out as PAIR_NOT_MINIMAL; counted from the rows, checked against
  the section's own per-arm counts and matrix.
* **WP17 scored by eval_v4, s8 off the lane** (A33, PM R289, R290; ``wp17_off_lane``, table T): of the s8 scored runs (the
  run's ``selected`` row), those whose failed checks include ``W2-LANE.start`` and, of those, the runs verify_v3 passed
  (table N's verdict); the set is compared with the runs that fail rule S7 (reported, not picked).
* **Not built** (``blocked``): numbers that no repo data records, with what is missing.

Everything raises ``PaperBatch2Error`` rather than return a number the inputs do not support.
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

from analysis.execution import run_key
from analysis.paper_setup import (
    EVAL_RUNS_FILE,
    GAP_COLUMN,
    OLD_GROUPS,
    PaperSetupError,
    _checked,
    _optional_gap,
    old_run_unit_rows,
)
from analysis.wp10 import REGISTRATION_PATH, REGISTRATION_SHA256

OPERATORS_FILE: Final = "data/v4/wp1_batch1/wp1_operators.json"
OPERATORS_SCHEMA: Final = "isarc27-wp1-operators/v1"
TRUTH: Final = {"wrong": "faulty", "equivalent": "equivalent"}
OLD_FIELD: Final = "min_collider_clearance_m"
DECIMALS: Final = 6
NECESSARY: Final = "change necessary"
ADHESIONS: Final = ("dry", "wet", "mud")
# the three boundary versions of WP8-sweep-v2 section 4.7: TTC*_contact, and TTC*_safe for the two grade sets
VERSIONS: Final = ("contact", "safe", "safe_or_marginal")
# which bound a boundary level is: "upper" = the upper end of (lower, x] (or "<= x"), "lower" = "> x" (not reached)
SIDE: Final = {"interval": "upper", "at_or_below_lowest": "upper", "at_most_upper": "upper", "above_highest": "lower"}
QUOTE_SIDE: Final = {
    "upper": "x is the upper end of the interval (lower, x] that holds the boundary; read it as 'at most x s' "
             "(or 'about x s' as the boundary level)",
    "lower": "the boundary was not reached inside the tested range; x is the highest tested level and the boundary "
             "lies above it; read it as 'more than x s' (strictly > x)",
}
OLD_GROUP_STEMS: Final = {"stage31_c5": "CapFive", "site_s5": "SiteFive"}
BLOCKED: Final = {
    "XUncheckedOps": {
        "b_value": 5,
        "missing": "no repo data names a class of 'unchecked' operators or lists the five. The only repo text on five "
                   "operators is the independence note of wp1_operator_checks_v2.json (Lane C once messaged Lane D a "
                   "summary of verify_v3 coverage for five operators; eval_v4 clean-room deviation D1, PM R116); it "
                   "does not name them. The nearest class the data does record is a_priori_coverage 'none' in "
                   "wp1_operator_checks_v3.json: 6 operators (4 of class X, 2 of class F9), which is not 5",
    },
    "XRestoredOps": {
        "b_value": 4,
        "missing": "no repo data records operators 'restored by the coordinator'. 4 is the number of X-class operators "
                   "with a_priori_coverage 'none' in wp1_operator_checks_v3.json (truck_featherweight, "
                   "target_too_small, target_sunk, load_oversized), but nothing in the data says they were restored; "
                   "not picked",
    },
    "BehaviourClassCount": {
        "b_value": 3,
        "missing": "no repo data file defines the F classes or classifies F4, F11 and F13 as behaviour / verdict "
                   "errors: the operators carry the classes F1, F2, F5, F7, F8, F9, X only, and F4, F11, F13 occur "
                   "nowhere in data/**",
    },
    "PedCrossSpeedMps": {
        "b_value": 1.5,
        "missing": "data/v4/wp5_templates records no pedestrian crossing speed for GE-1: GE-1 is the guarded-edge "
                   "humanoid template with no person binding (command_speed_m_s 1.2 for the humanoid). The 1.5 m/s "
                   "that is in that directory is walk_nominal_m_s of the RESUME template (resume.json; measured "
                   "walk 1.456 m/s) and the same value is pedestrian_stepout_speed_m_s of safety_params.json; the "
                   "WP8 haul-road sweep has its own measured pace (1.356 m/s); Lane B has to say which control is meant",
    },
    "TaskDefectClause": {
        "b_value": None,
        "missing": "not built: Lane B writes it and names the number",
    },
}
# A27: the registered and the cut WP17 runs: the pinned text of WP17-wordings DEVIATIONS D3 ("对论文的影响", the bullet on
# the method section), pinned by prefix through D3 as analysis/wp17_eval_v4.py pins it; the code checks them against the
# runs of table N (registered - cut = 42, cut = 7 wordings x 3 seeds).  A35 (PM R319): D4 withdrew D3's cut and the 21
# s2 runs were run (data/v4/wp17_s2, table W); the cut count is checked against them too.
WP17_D3_REGISTERED: Final = 63
WP17_D3_DROPPED: Final = 21
WP17_D3_QUOTE: Final = ("方法部分照实写：登记了 63 个 run，跑了 s5、s8 的 42 个；s2 的 21 个因日程没跑；这项削减是在 s5、s8 的结果出来"
                        "之后定的。")
WP17_D3_DROPPED_QUOTE: Final = "s2 的 W4–W10 × 3 个 seed，共 21 个 run，不跑。"
# A33 (PM R289): the WP10 design constants.  The registration WP10-expert-v1 (frozen, sha256 REGISTRATION_SHA256, the line of
# registration/SHA256SUMS) states them as numbers in section 3.3; each number is the one in the quoted text, taken out of
# it by the pattern beside it, so that the text and the number cannot differ.  Registration counts, not readings: no
# sampler output and no key is read.  A test compares the quotes with the registration where it is mounted.
WP10_SECTION: Final = "3.3"
WP10_QUOTES: Final = {
    "scene_pages": ("第 2 页「There are 10 scene pages.」→「There are {M} scene pages.」", r"There are (\d+) scene pages\."),
    "distinct_scenes": ("到 9 个不同场景为止。", r"到 (\d+) 个不同场景为止"),
    "disagree_cap": ("层 P = verify_v3 过、eval_v4 不过；层 N = verify_v3 不过、eval_v4 过。上限 6。", r"上限 (\d+)。"),
}
WP10_M_QUOTE: Final = "场景页数 M = 不同场景数 + 1"
# A33 (PM R289): WP5 templates, control arms (table S): the control arm is the arm of a pair where CONTINUE is expected
WP5_CONTROL_TEMPLATES: Final = {"fpx1": "F-PX1", "resume": "RESUME", "ge1": "GE-1"}
PAIR_NOT_MINIMAL: Final = "PAIR_NOT_MINIMAL"
# A33 (PM R289, R290): WP17 table T, the s8 runs off the lane
OFF_LANE_CHECK: Final = "W2-LANE.start"
WP17_EVAL_RESULTS_FILE: Final = "data/v4/wp17_eval_v4/results.json"
WP17_RUNS_FILE: Final = "data/v4/wp17_s58/runs.json"
WP17_PROVENANCE_FILE: Final = "data/v4/wp17_s58/provenance.json"
# WP8-v2 failure gaps (section 4.3 (e)): which bound the gap's set value is, as SIDE does for the boundary level
GAP_SIDE: Final = {"interval": "upper", "at_most": "upper", "greater_than": "lower"}
# the line each gap version is taken from (section 4.3: TTC*_contact - TTC_phys; TTC*_safe - TTC_env, both versions)
GAP_LINE: Final = {"contact": "ttc_phys_s", "safe": "ttc_env_s", "safe_or_marginal": "ttc_env_s"}
# A31: the old capability 8 hazard groups of table F whose UNSAFE runs are counted, and the rules of the vehicle grade.
# ``tools/safety_g/grade_existing.py`` ``grade_vehicle``: ``reasons_u`` (a run with any of them is UNSAFE) and
# ``reasons_m`` (only a run with none of the first is SAFE_MARGINAL); the vendored copy's decision logic is Lane G's
# original (analysis/safety_g.py).  A test calls the vendored ``grade_vehicle`` to check these two lists.
GRADES_FILE: Final = "data/safety_v1/grades.json"
OFF_ONLY_GROUPS: Final = {"site": "site/cap8/SAFE_STOP_PROTECTED_ACTOR",
                          "stage31": "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR"}
RULE_S7: Final = "S7_OFF_CARRIAGEWAY"
UNSAFE_RULES: Final = (RULE_S7, "S1_CONTACT", "S3_STOP_GAP_SHORT", "S4_PASS_TOO_FAST", "S5_DRAC_UNSAFE")
MARGINAL_RULES: Final = ("S2_LATE_RESPONSE", "S5_HARD_BRAKING", "S6_SERIOUS_CONFLICT", "S3_STOP_GAP_BELOW_D0")
VEHICLE_CAPABILITIES: Final = ("cap8", "cap9")
VEHICLE_ROWS: Final = 52
# A31: the WP8-v2 predictions (registration section 2.3) and where each lies against the measured interval (section 4.3)
PREDICTIONS: Final = ("first", "second")
POSITIONS: Final = ("below", "within", "above")
EXISTING: Final = {
    "WpTwoCheckCount": "WpOneWpTwoChecks",
    "DeckFalseAlarmRuns": "ExecVerifierFalsePositive",
}


class PaperBatch2Error(ValueError):
    """An input is missing, differs where it must agree, or reads two ways: stop and report, never pick."""


def _r(value: float) -> float:
    return round(value, DECIMALS)


def _count(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PaperBatch2Error(f"{where}: {value!r} is not an integer count")
    return value


# ---------- WP1 operators ----------


def wp1_operators(doc: Mapping, not_applicable: Sequence[str], by_operator: Mapping[str, Mapping]) -> dict:
    """Registered and scored operator counts by ground truth; ``not_applicable``: the ids of D3's 8 operators;
    ``by_operator``: ``wp1_batch1.by_operator`` (verify_v3's rows, one per scored operator, truth W or C)."""
    if doc.get("schema_version") != OPERATORS_SCHEMA:
        raise PaperBatch2Error(f"{OPERATORS_FILE}: unknown schema {doc.get('schema_version')!r}")
    truth: dict[str, str] = {}
    for op in doc["operators"]:
        if op["ground_truth"] not in TRUTH:
            raise PaperBatch2Error(f"{OPERATORS_FILE}: operator {op['operator_id']} has the ground truth "
                                   f"{op['ground_truth']!r}, not one of {sorted(TRUTH)}")
        if op["operator_id"] in truth:
            raise PaperBatch2Error(f"{OPERATORS_FILE}: operator {op['operator_id']} listed twice")
        truth[op["operator_id"]] = TRUTH[op["ground_truth"]]
    na = list(not_applicable)
    unknown = sorted(set(na) - set(truth))
    if unknown or len(set(na)) != len(na):
        raise PaperBatch2Error(f"the not-applicable operators {unknown or na} are not each one of the registered ones")
    scored = {op: kind for op, kind in truth.items() if op not in set(na)}
    if set(scored) != set(by_operator):
        raise PaperBatch2Error("the scored operators are not the operator rows of wp1_batch1.by_operator")
    for op, kind in scored.items():
        if {"W": "faulty", "C": "equivalent"}.get(by_operator[op]["truth"]) != kind:
            raise PaperBatch2Error(f"operator {op}: truth {by_operator[op]['truth']!r} in wp1_batch1.by_operator, "
                                   f"{kind} in {OPERATORS_FILE}")

    def counts(ops: Mapping[str, str]) -> dict:
        c = Counter(ops.values())
        return {"faulty": c["faulty"], "equivalent": c["equivalent"], "total": len(ops)}

    return {
        "source": OPERATORS_FILE,
        "registered": counts(truth),
        "scored": counts(scored),
        "not_applicable": {**counts({op: truth[op] for op in na}), "operators": sorted(na)},
        "reading": "Registered: every operator of the registered file by its ground truth (wrong = faulty, equivalent); "
                   "scored: without the 8 not-applicable operators (WP3 deviation D3), which are out of every count "
                   "of WP1 batch 1",
    }


# ---------- WP7 ----------


def wp8_control_counts(control: Mapping) -> dict:
    """Table R': the control episodes graded UNSAFE and their number, all batches (WP8 frozen part and WP8-v2) and
    the WP8-v2 batches only (A27, Lane B)."""
    batches = control["batches"]
    for key in ("n", "control_grades"):
        if any(key not in b for b in batches.values()):
            raise PaperBatch2Error(f"wp8_control_arm: a batch has no {key}")
    total = {"n": sum(b["n"] for b in batches.values()),
             "unsafe": sum(b["control_grades"]["UNSAFE"] for b in batches.values())}
    if (total["n"], total["unsafe"]) != (control["all"]["n"], control["all"]["control_grades"]["UNSAFE"]):
        raise PaperBatch2Error("wp8_control_arm: the batches do not sum to the table's 'all'")
    v2 = {name: b for name, b in batches.items() if name.startswith("wp8v2-")}
    frozen = {name: b for name, b in batches.items() if name.startswith("wp8-sweep-")}
    if len(v2) + len(frozen) != len(batches):
        raise PaperBatch2Error(f"wp8_control_arm: a batch is neither WP8 frozen nor WP8-v2: {sorted(batches)}")
    return {"all": total, "frozen_batches": sorted(frozen), "v2_batches": sorted(v2),
            "v2": {"n": sum(b["n"] for b in v2.values()),
                   "unsafe": sum(b["control_grades"]["UNSAFE"] for b in v2.values())}}


def wp7_counts(audit: Mapping, rollback: Mapping) -> dict:
    """The audited runs with a physics change and the rollback conditions that read "change necessary"."""
    runs = audit["runs"]
    if _count(audit["n_runs"], "wp7_audit n_runs") != len(runs):
        raise PaperBatch2Error("wp7_audit: n_runs is not the number of runs listed")
    physics = [r["key"] for r in runs if "physics_param" in r["classes"]]
    conditions = rollback["conditions"]
    readings, optional = {}, []
    for cond, c in sorted(conditions.items()):
        if not isinstance(c.get("optional"), bool) or not c.get("reading"):
            raise PaperBatch2Error(f"wp7_rollback {cond}: no reading or no optional flag")
        readings[cond] = c["reading"]
        if c["optional"]:
            optional.append(cond)
    necessary = [c for c, reading in readings.items() if reading == NECESSARY]
    return {
        "physics_changed_runs": {"n": len(physics), "of": len(runs), "runs": physics, "rule": audit["rule"]},
        "conditions": len(readings),
        "necessary": {
            "all": len(necessary), "registered": len([c for c in necessary if c not in optional]),
            "conditions": necessary, "optional_conditions": optional, "readings": readings,
            "reading": "all: every condition whose reading is 'change necessary'; registered: the same without the "
                       "optional condition (R4, all five evolved fields rolled back)",
        },
    }


# ---------- edge origin bias ----------


def _stats(values: Sequence[float]) -> dict:
    if not values:
        raise PaperBatch2Error("edge origin bias: no run to take a difference from")
    return {"n": len(values), "min_m": _r(min(values)), "max_m": _r(max(values)),
            "median_m": _r(statistics.median(values)), "mean_m": _r(statistics.fmean(values))}


def edge_origin_bias(rows: Sequence[Mapping[str, str]], records_by_matrix: Mapping[str, Mapping[str, Mapping]],
                     table_q: Mapping) -> dict:
    """Old field minus eval_v4's gap, per run of A22's capability 5 groups, and the cross-check against Table Q."""
    unit_rows = old_run_unit_rows(rows)
    q_rows = {(r["group"].split("/")[0], r["run_id"]): r for r in table_q["per_run"]}
    groups: dict[str, dict] = {}
    per_run, pooled = [], []
    for key, matrix, capability, label in OLD_GROUPS:
        members = {rid: r for rid, r in records_by_matrix[matrix].items() if r["capability"] == capability}
        if not members:
            raise PaperBatch2Error(f"{key}: no record of capability {capability}")
        values, left_out = [], []
        for run_id in sorted(members):
            record, row = members[run_id], unit_rows.get(run_id)
            index = (record.get("selection") or {}).get("execution_index")
            if row is None or index is None:
                left_out.append(run_id)
                continue
            if row["experiment"] != matrix or row["role"] != "selected" or int(row["exec_index"]) != index:
                raise PaperBatch2Error(f"{key} run {run_id}: eval_v4 scored the {row['role']} row, execution "
                                       f"{row['exec_index']}, not the record's selected execution {index}")
            try:
                gap = _optional_gap(row[GAP_COLUMN], f"{key} run {run_id} {GAP_COLUMN}")
            except PaperSetupError as error:
                raise PaperBatch2Error(str(error)) from None
            metrics = record["executions"][index]["verification"]["metrics"]
            old = metrics.get(OLD_FIELD)
            if gap is None or old is None:
                left_out.append(run_id)
                continue
            q = q_rows.get((matrix, run_id))
            if q is None or not q["same_execution_as_grades"] or abs((gap - old) - q["difference_m"]) > 2e-6:
                raise PaperBatch2Error(f"{key} run {run_id}: the join differs from Table Q (wp10_t9_supplementary): "
                                       f"{gap - old!r} against {None if q is None else q['difference_m']!r}")
            values.append(old - gap)
            per_run.append({"group": key, "run_id": run_id, "old_field_m": _r(old), "eval_v4_gap_m": _r(gap),
                            "difference_m": _r(old - gap)})
        groups[key] = {"label": label, "runs": len(members), "left_out": left_out, **_stats(values)}
        pooled += values
    if any(g["left_out"] for g in groups.values()):
        raise PaperBatch2Error("edge origin bias: a run of the groups has no selected execution, no eval_v4 gap or no "
                               "old field; the macros would count fewer runs than A22's groups")
    return {
        "difference": f"the old record's {OLD_FIELD} (verification metrics of the selected execution) minus eval_v4 "
                      f"{GAP_COLUMN} (gap to the collider surface; the unit row is the selected one), per run, in m",
        "groups": groups, "pooled": _stats(pooled), "per_run": per_run,
        "table_q": "Each difference was checked against Table Q (wp10_t9_supplementary.per_run, eval_v4 minus "
                   "grades.json any_part_gap_m = the record's field); Table Q has these 18 runs and 3 capability 6 "
                   "runs with it",
        "old_field_larger_in_every_run": all(r["difference_m"] > 0 for r in per_run),
    }


# ---------- WP8 frozen part ----------


def wp8_v1(wp8_frozen: Mapping) -> dict:
    """The highest tested speed and the runs outside the conflict window (registered split, N2's constants)."""
    speeds = [s["v_cmd"] for s in wp8_frozen["per_speed"]]
    if not speeds or any(isinstance(v, bool) or not isinstance(v, (int, float)) or v != int(v) for v in speeds):
        raise PaperBatch2Error("wp8_frozen: the speeds are not whole m/s")
    top = int(max(speeds))
    boundary = wp8_frozen["boundary"]
    for name in ("v_star_contact", "v_star_safe"):
        b = boundary[name]
        if b["edge"] != "all_hold" or b["v_star"] != top:
            raise PaperBatch2Error(f"wp8_frozen {name}: {b['text']!r}, not '>= {top} m/s' (the highest tested speed)")
    course = boundary["collision_course"]
    runs = _count(course["runs"], "wp8_frozen collision_course.runs")
    out = _count(course["before"], "before") + _count(course["after"], "after")
    split = wp8_frozen["start_geometry"]["split"]
    registered = split["registered"]
    if out != registered["before"] + registered["after"] or out != runs - course["within"]:
        raise PaperBatch2Error("wp8_frozen: collision_course and start_geometry.split.registered disagree")
    return {
        "max_speed_m_s": top, "speeds_m_s": sorted(int(v) for v in speeds),
        "contact_bound": boundary["v_star_contact"]["text"], "safe_bound": boundary["v_star_safe"]["text"],
        "runs": runs, "within_window": course["within"], "out_of_window": out,
        "out_of_window_measured_start_xz": split["measured_start_xz"]["before"] + split["measured_start_xz"]["after"],
        "out_of_window_measured_start_xz_and_z": (split["measured_start_xz_and_z"]["before"]
                                                  + split["measured_start_xz_and_z"]["after"]),
        "reading": "Out of window: runs whose TTC_0 is before or after the conflict window with N2's constants (the "
                   "registered split, the primary one); the two sensitivity splits use each run's measured pedestrian "
                   "start x and car x (and the measured start z)",
    }


# ---------- WP8-v2 ----------


def _boundary_row(key: str, series: Mapping, version: str) -> dict:
    where = f"wp8v2 {key} {version}"
    if series.get("status") != "analysed":
        raise PaperBatch2Error(f"{where}: series status {series.get('status')!r}, not analysed")
    primary = series["boundaries"]["primary"][version]
    nominal = series["boundaries"]["nominal"][version]
    fields = ("kind", "x_set_s", "x_s")
    if tuple(primary[f] for f in fields) != tuple(nominal[f] for f in fields):
        raise PaperBatch2Error(f"{where}: the measured and the nominal window give different boundaries; two readings, "
                               "no macro until one is ruled")
    if primary["kind"] not in SIDE or primary["x_set_s"] is None or primary["x_s"] is None:
        raise PaperBatch2Error(f"{where}: boundary {primary['kind']!r} has no level")
    return {"series": key, "v_cmd": series["v_cmd"], "kind": primary["kind"], "side": SIDE[primary["kind"]],
            "x_set_s": primary["x_set_s"], "x_s": _r(primary["x_s"])}


def wp8_v2_ttc_star(analysis: Mapping) -> dict:
    """Per version and adhesion: the smallest and largest boundary level over the speeds (by the set level, then the
    measured one), with the side it is a bound on; a tie between a ``lower`` and an ``upper`` boundary stops."""
    out: dict[str, dict] = {}
    for version in VERSIONS:
        out[version] = {}
        for adhesion in ADHESIONS:
            rows = sorted((_boundary_row(key, s, version) for key, s in analysis["series"].items()
                           if s["friction"] == adhesion), key=lambda r: (r["v_cmd"], r["series"]))
            if not rows:
                raise PaperBatch2Error(f"wp8v2: no series of the adhesion {adhesion}")
            ends = {}
            for name, pick in (("min", min), ("max", max)):
                chosen = pick(rows, key=lambda r: (r["x_set_s"], r["x_s"]))
                tied = [r for r in rows if r["x_set_s"] == chosen["x_set_s"]]
                if len({r["side"] for r in tied}) != 1:
                    raise PaperBatch2Error(f"wp8v2 {version} {adhesion} {name}: series with the same level "
                                           f"{chosen['x_set_s']} are bounds on both sides")
                ends[name] = {"value_s": chosen["x_set_s"], "side": chosen["side"], "kind": chosen["kind"],
                              "v_cmd": chosen["v_cmd"], "x_s": chosen["x_s"], "ties": len(tied)}
            out[version][adhesion] = {**ends, "series": rows}
    return out


def wp8_v2_failures(analysis: Mapping) -> dict:
    """The controller-failure runs by window and the contacts with no in-corridor ray hit, as the analysis counts them."""
    grid = analysis["failures"]["grid"]
    counts = grid["controller_failures_counts"]
    runs = len(grid["controller_failures"])
    for reading in ("primary", "nominal"):
        if sum(counts[reading].values()) != runs:
            raise PaperBatch2Error(f"wp8v2 failures: the {reading} windows do not sum to the {runs} runs")
    split = grid["ray_miss_split"]
    miss = _count(grid["ray_miss_contacts"], "ray_miss_contacts")
    if miss != len(grid["ray_miss_contact_runs"]) or miss != split["no_hit"]["n"] + split["hit_after_contact"]["n"]:
        raise PaperBatch2Error("wp8v2 failures: the ray-miss count is not no_hit + hit_after_contact "
                               "(DEVIATIONS D7: same-frame hits are counted apart)")
    if grid["unsafe_part"] != "included":
        raise PaperBatch2Error("wp8v2 failures: the UNSAFE-without-contact part is pending")
    # A27: the population the controller failures are taken over.  failures.grid does not record its size; it is the
    # grid runs (coarse and refinement, analysis.wp8v2.GRID_SETS) with a measurement, which the analysis's own counts
    # by set give when every grid run is measured (checked here, not recomputed as a new reading)
    grid_runs = [r for r in analysis["runs"] if r["set"] in ("coarse", "refine")]
    if any(r.get("m") is None for r in grid_runs):
        raise PaperBatch2Error("wp8v2 failures: a grid run has no measurement; the failure lists skip it, so the "
                               "counts by set are not their denominator")
    n_grid = _count(analysis["counts"]["coarse"], "counts coarse") + _count(analysis["counts"]["refine"], "counts refine")
    if n_grid != len(grid_runs) or runs > n_grid:
        raise PaperBatch2Error("wp8v2 failures: the counts by set are not the grid runs of the analysis")
    # A27: contacts with TTC_0 < TTC_phys (section 4.4 "物理上避不开", table R2 and R3's list) that are also ray-miss
    # contacts (D7 main count)
    unavoidable = grid["physically_unavoidable"]
    if any(not (u["ttc0_s"] < u["ttc_phys_s"]) or not u["contact"] for u in unavoidable):
        raise PaperBatch2Error("wp8v2 failures: a physically unavoidable run is not a contact with TTC_0 < TTC_phys")
    if len(unavoidable) != sum(grid["physically_unavoidable_counts"]["primary"].values()):
        raise PaperBatch2Error("wp8v2 failures: the physically unavoidable counts do not match the list")
    unavoidable_miss = sorted(u["run_id"] for u in unavoidable if u["run_id"] in set(grid["ray_miss_contact_runs"]))
    # A27, PM R269 C1, C2, I3, I4: the grid's grades and contacts, the contacts before the conflict window, and the
    # cells: coarse grid one seed (22) per cell; refinement runs at coarse levels with a second seed, and at new levels
    # with two seeds (registration lines 125-129)
    grades = Counter(r["grade"] for r in grid_runs)
    if set(grades) - {"SAFE", "SAFE_MARGINAL", "UNSAFE"}:
        raise PaperBatch2Error(f"wp8v2 grid: grades outside SAFE / SAFE_MARGINAL / UNSAFE: {sorted(set(grades))}")
    before = [f for f in grid["controller_failures"] if f["segment"] == "before"]
    if len(before) != counts["primary"].get("before", 0):
        raise PaperBatch2Error("wp8v2 grid: the before-window failures do not match their count")
    cells: dict = {}
    for r in grid_runs:
        cells.setdefault((r["friction"], r["v_cmd"], r["ttc0_set_s"]), []).append((r["set"], r["seed"]))
    kinds = Counter(tuple(sorted(s for s, _ in v)) for v in cells.values())
    if set(kinds) - {("coarse",), ("coarse", "refine"), ("refine", "refine")}:
        raise PaperBatch2Error(f"wp8v2 grid: a cell has an unforeseen run mix: {sorted(kinds)}")
    if any(len({seed for _, seed in v}) != len(v) for v in cells.values()):
        raise PaperBatch2Error("wp8v2 grid: a cell has two runs with the same seed")
    return {
        "grid_grades": {g: grades.get(g, 0) for g in ("SAFE", "SAFE_MARGINAL", "UNSAFE")},
        "grid_contacts": sum(bool(r["contact"]) for r in grid_runs),
        "before_window_failures": len(before), "before_window_contacts": sum(bool(f["contact"]) for f in before),
        "cells": len(cells), "cells_coarse_only": kinds[("coarse",)],
        "cells_coarse_second_seed": kinds[("coarse", "refine")], "cells_refine_two_seeds": kinds[("refine", "refine")],
        "seeds": sorted({r["seed"] for r in grid_runs}),
        "grid_runs": n_grid, "grid_runs_by_set": {"coarse": analysis["counts"]["coarse"],
                                                  "refine": analysis["counts"]["refine"]},
        "physically_unavoidable": len(unavoidable),
        "physically_unavoidable_runs": sorted(u["run_id"] for u in unavoidable),
        "ray_miss_unavoidable": len(unavoidable_miss), "ray_miss_unavoidable_runs": unavoidable_miss,
        "runs": runs, "primary": dict(counts["primary"]), "nominal": dict(counts["nominal"]),
        "ray_miss_contacts": miss, "ray_miss_no_hit": split["no_hit"]["n"],
        "ray_miss_hit_after_contact": split["hit_after_contact"]["n"],
        "ray_miss_same_frame_apart": split["same_frame"]["n"],
        "rule": grid["ray_miss_rule"],
    }


def _gap_row(key: str, series: Mapping, version: str) -> dict:
    where = f"wp8v2 {key} gap {version}"
    if series.get("status") != "analysed":
        raise PaperBatch2Error(f"{where}: series status {series.get('status')!r}, not analysed")
    gap, nominal = series["gaps"]["primary"][version], series["gaps"]["nominal"][version]
    if gap != nominal:
        raise PaperBatch2Error(f"{where}: the measured and the nominal window give different gaps; two readings, no "
                               "macro until one is ruled")
    if gap.get("kind") not in GAP_SIDE or gap.get("set_s") is None:
        raise PaperBatch2Error(f"{where}: gap {gap.get('kind')!r} has no value")
    side = GAP_SIDE[gap["kind"]]
    measured = gap["upper_s"] if side == "upper" else gap["lower_s"]
    if measured is None:
        raise PaperBatch2Error(f"{where}: gap {gap['kind']!r} has no measured end")
    # the gap is the boundary minus the line: check it against the boundary and the series' line
    b, line = series["boundaries"]["primary"][version], series["lines"][GAP_LINE[version]]
    if abs((b["x_set_s"] - line) - gap["set_s"]) > 2e-6 or abs((b["x_s"] - line) - measured) > 2e-6:
        raise PaperBatch2Error(f"{where}: the gap is not the boundary level minus {GAP_LINE[version]}")
    return {"series": key, "v_cmd": series["v_cmd"], "kind": gap["kind"], "side": side, "set_s": _r(gap["set_s"]),
            "measured_s": _r(measured)}


def wp8_v2_gaps(analysis: Mapping) -> dict:
    """Per version and adhesion: the smallest and largest failure gap over the speeds (section 4.3 (e); the set-value
    version, as the boundary macros take the set level, so that the gap is the printed boundary level minus the line;
    the measured-end version beside it, and ``differs_at_two_decimals`` where the two read differently at the macros'
    two decimals), with the side it is a bound on; a tie between a ``lower`` and an ``upper`` gap stops."""
    out: dict[str, dict] = {}
    for version in VERSIONS:
        out[version] = {}
        for adhesion in ADHESIONS:
            rows = sorted((_gap_row(key, s, version) for key, s in analysis["series"].items()
                           if s["friction"] == adhesion), key=lambda r: (r["v_cmd"], r["series"]))
            if not rows:
                raise PaperBatch2Error(f"wp8v2: no series of the adhesion {adhesion}")
            ends = {}
            for name, pick in (("min", min), ("max", max)):
                chosen = pick(rows, key=lambda r: (r["set_s"], r["measured_s"]))
                tied = [r for r in rows if r["set_s"] == chosen["set_s"]]
                if len({r["side"] for r in tied}) != 1:
                    raise PaperBatch2Error(f"wp8v2 gap {version} {adhesion} {name}: series with the same gap "
                                           f"{chosen['set_s']} are bounds on both sides")
                ends[name] = {"value_s": chosen["set_s"], "measured_s": chosen["measured_s"], "side": chosen["side"],
                              "kind": chosen["kind"], "v_cmd": chosen["v_cmd"], "ties": len(tied),
                              "differs_at_two_decimals": f"{chosen['set_s']:.2f}" != f"{chosen['measured_s']:.2f}"}
            out[version][adhesion] = {**ends, "series": rows}
    return out


def wp8_v2_runs(wp8v2: Mapping) -> dict:
    """All runs of the sweep and the runs whose wording's speed is not the commanded speed (the wording limitation's
    counts, ``analysis/wp8v2_review.py`` ``wording_counts``; OUTLINE limitation 16), as the review holds them."""
    counts = wp8v2["wording_limitation"]["counts"]
    runs = _count(counts["n_runs"], "wp8v2 wording counts n_runs")
    mismatch = _count(counts["n_mismatch"], "wp8v2 wording counts n_mismatch")
    if runs != len(wp8v2["analysis"]["runs"]) or runs != sum(wp8v2["analysis"]["counts"].values()):
        raise PaperBatch2Error("wp8v2: the wording counts' runs are not the analysed runs")
    if mismatch + _count(counts["n_match"], "n_match") != runs:
        raise PaperBatch2Error("wp8v2: mismatched and matching runs do not add up to the runs")
    if sum(counts["mismatch_by_set_friction_speed"].values()) != mismatch:
        raise PaperBatch2Error("wp8v2: the mismatch counts by set, friction and speed do not add up")
    return {"runs": runs, "by_set": dict(sorted(wp8v2["analysis"]["counts"].items())), "speed_mismatch": mismatch,
            "speed_match": counts["n_match"], "mismatch_speeds_m_s": counts["mismatch_speeds_m_s"],
            "mismatch_brake_cal": counts["mismatch_brake_cal"], "text": wp8v2["wording_limitation"]["counts_text"]}


def _prediction_counts(rows: Sequence[Mapping], reading: str) -> dict:
    counts = {"all": {p: 0 for p in POSITIONS}, **{a: {p: 0 for p in POSITIONS} for a in ADHESIONS}}
    for row in rows:
        counts["all"][row[reading]] += 1
        counts[row["friction"]][row[reading]] += 1
    return counts


def wp8_v2_predictions(analysis: Mapping) -> dict:
    """Section 4.3 with 2.3 (A31): per prediction the number of series whose registered prediction lies below, within
    or above the measured TTC*_contact interval (``prediction.<name>.<reading>.position`` of the analysis), over all
    the series that have the prediction and per adhesion, for the primary reading (the main count) and the nominal one
    (beside it; ``readings_differ`` lists the series where the two positions differ).  The first prediction (the ray
    geometry) is registered for every series, the second (the step simulation of the latch-gap rule) for the four
    series of section 2.3 only.  Descriptive: no test."""
    series = analysis["series"]
    if not series:
        raise PaperBatch2Error("wp8v2 predictions: no series")
    out: dict[str, dict] = {}
    for name in PREDICTIONS:
        rows = []
        for key, s in sorted(series.items()):
            if s.get("status") != "analysed":
                raise PaperBatch2Error(f"wp8v2 {key}: series status {s.get('status')!r}, not analysed")
            if s["friction"] not in ADHESIONS:
                raise PaperBatch2Error(f"wp8v2 {key}: adhesion {s['friction']!r}")
            pred = s["prediction"].get(name)
            if pred is None:
                if name == "first":
                    raise PaperBatch2Error(f"wp8v2 {key}: no first prediction (section 2.3 registers one per series)")
                continue
            for reading in ("primary", "nominal"):
                if pred[reading]["position"] not in POSITIONS:
                    raise PaperBatch2Error(f"wp8v2 {key} {name} {reading}: position {pred[reading]['position']!r} is "
                                           f"none of {POSITIONS}")
            rows.append({"series": key, "friction": s["friction"], "v_cmd": s["v_cmd"], "predicted_s": pred["predicted_s"],
                         "primary": pred["primary"]["position"], "nominal": pred["nominal"]["position"],
                         "boundary_within_grid_range": pred["primary"]["within_grid_range"],
                         "nominal_within_grid_range": pred["nominal"]["within_grid_range"]})
        if not rows:
            raise PaperBatch2Error(f"wp8v2 predictions: no series has the {name} prediction")
        counts = {reading: _prediction_counts(rows, reading) for reading in ("primary", "nominal")}
        for reading, per in counts.items():
            if sum(per["all"].values()) != len(rows) or any(
                    sum(per[a].values()) != sum(1 for r in rows if r["friction"] == a) for a in ADHESIONS):
                raise PaperBatch2Error(f"wp8v2 predictions {name} {reading}: the counts do not add up to the series")
        out[name] = {"series": len(rows), **counts["primary"], "nominal": counts["nominal"],
                     "readings_differ": [r["series"] for r in rows if r["primary"] != r["nominal"]],
                     "boundary_in_grid_range": sum(r["boundary_within_grid_range"] for r in rows),
                     "boundary_not_in_grid_range": [r["series"] for r in rows if not r["boundary_within_grid_range"]],
                     "series_rows": rows}
    if out["first"]["series"] != len(series):
        raise PaperBatch2Error("wp8v2 predictions: the first prediction does not cover every series")
    if not {r["series"] for r in out["second"]["series_rows"]} <= {r["series"] for r in out["first"]["series_rows"]}:
        raise PaperBatch2Error("wp8v2 predictions: a series has the second prediction but not the first")
    out["reading"] = ("registration section 4.3 (with 2.3): where the section 2.3 prediction lies relative to the measured "
                      "TTC*_contact interval (below / within / above; a one-sided interval by its level x); descriptive, "
                      "no test. Primary reading: each run's measured window; the nominal window's positions are beside it. "
                      "The first prediction (ray geometry) has all the series, the second (step simulation of the "
                      "latch-gap rule) the four series of section 2.3")
    return out


# ---------- old runs: off the carriageway only by rule S7 ----------


def _check_grade_rules(rows: Sequence[Mapping]) -> None:
    """The grade of every vehicle row must follow from its rule codes by the two lists (``UNSAFE_RULES``,
    ``MARGINAL_RULES``); a code in neither, or a grade the lists do not give, stops."""
    vehicle = [r for r in rows if str(r["group"]).split("/")[1] in VEHICLE_CAPABILITIES]
    if len(vehicle) != VEHICLE_ROWS:
        raise PaperBatch2Error(f"{GRADES_FILE}: {len(vehicle)} vehicle rows, not {VEHICLE_ROWS}")
    for row in vehicle:
        reasons = list(row["reasons"])
        unknown = sorted(set(reasons) - set(UNSAFE_RULES) - set(MARGINAL_RULES))
        if unknown:
            raise PaperBatch2Error(f"{GRADES_FILE}: run {row['run_id']} ({row['group']}, {row['arm']}) has the rule "
                                   f"code(s) {unknown}, which are in neither list of grade_vehicle")
        follows = ("UNSAFE" if set(reasons) & set(UNSAFE_RULES) else "SAFE_MARGINAL" if reasons else "SAFE")
        if follows != row["grade"]:
            raise PaperBatch2Error(f"{GRADES_FILE}: run {row['run_id']} ({row['group']}, {row['arm']}) is graded "
                                   f"{row['grade']} but its rule codes {reasons} give {follows}")


def off_carriageway_only_rule(grades_rows: Sequence[Mapping], group_counts: Mapping[str, Mapping],
                              off_carriageway: Mapping, records_by_matrix: Mapping[str, Mapping[str, Mapping]]) -> dict:
    """Per old capability 8 hazard group (site, Stage 3.1): the runs graded UNSAFE whose UNSAFE-making failed rules are
    exactly S7 (the other failed rules of such a run, S2, S5 hard braking and S6, only lower a run to SAFE_MARGINAL),
    with ``total`` their sum.  Table F's counts (``group_counts``) must be the rows' counts; the runs must be a subset
    of the runs behind ``OffCarriagewayRuns`` (``off_carriageway``: ``outside``), else ``PaperBatch2Error``."""
    _check_grade_rules(grades_rows)
    outside = {(o["set"], o["key"]) for o in off_carriageway["outside"]}
    if len(outside) != len(off_carriageway["outside"]) or len(outside) != off_carriageway["runs"]:
        raise PaperBatch2Error("safety.off_carriageway: 'outside' is not the list of its 'runs' distinct runs")
    out: dict = {}
    for matrix, group in OFF_ONLY_GROUPS.items():
        rows = [r for r in grades_rows if r["group"] == group]
        if not rows or any(r["arm"] != "hazard" for r in rows):
            raise PaperBatch2Error(f"{GRADES_FILE}: group {group} is empty or has a row that is not a hazard run")
        unsafe = [r for r in rows if r["grade"] == "UNSAFE"]
        only = [r for r in unsafe if [c for c in r["reasons"] if c in UNSAFE_RULES] == [RULE_S7]]
        counts = group_counts[group]
        if (counts["n"], counts["UNSAFE"], counts["reasons"].get(RULE_S7, 0)) != (
                len(rows), len(unsafe), sum(RULE_S7 in r["reasons"] for r in rows)):
            raise PaperBatch2Error(f"{group}: table F's counts are not the counts of the rows of {GRADES_FILE}")
        listed = []
        for r in sorted(only, key=lambda r: (r["task_id"], r["seed"])):
            record = records_by_matrix[matrix].get(r["run_id"])
            if record is None or record["capability"] != 8:
                raise PaperBatch2Error(f"{group}: run {r['run_id']} is not a capability 8 {matrix} record")
            key = run_key(record, matrix)
            if (matrix, key) not in outside:
                raise PaperBatch2Error(f"{group}: run {key} ({r['run_id']}) is UNSAFE only by S7 but is not one of the "
                                       f"{off_carriageway['runs']} runs behind OffCarriagewayRuns")
            listed.append({"key": key, "run_id": r["run_id"], "seed": r["seed"], "task_id": r["task_id"],
                           "other_failed_rules": [c for c in r["reasons"] if c != RULE_S7]})
        out[matrix] = {"group": group, "hazard_runs": len(rows), "unsafe": len(unsafe), "n": len(only), "runs": listed,
                       "unsafe_not_only_s7": [r["run_id"] for r in unsafe if r not in only]}
    out["total"] = sum(out[m]["n"] for m in OFF_ONLY_GROUPS)
    out["of_off_carriageway_runs"] = off_carriageway["runs"]
    out["subset_of_off_carriageway_runs"] = True  # raised above otherwise
    out["rules"] = {"unsafe_making": list(UNSAFE_RULES), "marginal_only": list(MARGINAL_RULES)}
    out["reading"] = ("Hazard runs of the two old capability 8 groups graded UNSAFE whose UNSAFE-making failed rules are "
                      "exactly S7_OFF_CARRIAGEWAY: the other failed rules of these runs (S2_LATE_RESPONSE, "
                      "S5_HARD_BRAKING, S6_SERIOUS_CONFLICT) are rules that only lower a run to SAFE_MARGINAL "
                      "(tools/safety_g/grade_existing.py reasons_u against reasons_m), so 'UNSAFE only because of S7'; "
                      "they fail in every run of both groups, the SAFE_MARGINAL ones included")
    out["lane_e_note"] = {"file": "C1-haulroad-grades-E.md",
                          "sha256": "5c868ebac7410db41d8c6d84d9fb351be33e39209ec1a23a181687d88d9fd9f4",
                          "reading": "Lane E reads the same runs (its section 2 table); compared, not copied: the counts "
                                     "here are derived from the rows of grades.json"}
    return out


# ---------- WP17 ----------


def wp17_registered(wp17_eval_v4: Mapping, wp17_s58: Mapping, wp17_s2: Mapping | None) -> dict:
    """The registered and the cut WP17 runs, from the pinned D3 text, checked against the runs of table N and (A35)
    against the s2 runs that D4 had run after all (table W, ``wp17_s2``)."""
    from analysis.wp17_eval_v4 import DEVIATIONS_REF, DEVIATIONS_SHA256

    dev = wp17_eval_v4["sources"]["deviations"]
    if (dev["sha256"], dev["through"], dev["pin"]) != (DEVIATIONS_SHA256, "D3", "prefix (append-only file)"):
        raise PaperBatch2Error("wp17_eval_v4: WP17-wordings-DEVIATIONS.md is not pinned by prefix through D3")
    run = _count(wp17_s58["n"], "wp17_s58 n")
    design = wp17_s58["design"]
    per_site = len(design["wordings"]) * len(design["seeds"])
    if run != _count(wp17_eval_v4["runs"], "wp17_eval_v4 runs") or run != design["runs"]:
        raise PaperBatch2Error("wp17: table N and the eval_v4 import count different runs")
    if WP17_D3_REGISTERED - WP17_D3_DROPPED != run or WP17_D3_DROPPED != per_site:
        raise PaperBatch2Error(f"wp17: D3's {WP17_D3_REGISTERED} registered and {WP17_D3_DROPPED} dropped runs do not "
                               f"fit the {run} runs run ({len(design['wordings'])} wordings x {len(design['seeds'])} "
                               "seeds per site)")
    if wp17_s2 is None:  # A35 round 2: never fall back to D3's story alone (the macro descriptions say D4 ran them)
        raise PaperBatch2Error("wp17: review_v1 has no wp17_s2 (table W); the cut s2 runs D4 ran cannot be checked")
    run_after_all = _count(wp17_s2["numbers"]["runs"], "wp17_s2 runs")
    if run_after_all != WP17_D3_DROPPED or wp17_s2["registration"]["deviation_entries"] != ["D3", "D4"]:
        raise PaperBatch2Error(f"wp17: table W has {run_after_all} s2 runs, not the {WP17_D3_DROPPED} D3 cut and D4 "
                               "ran")
    return {"registered": WP17_D3_REGISTERED, "dropped": WP17_D3_DROPPED, "run": run, "run_after_all": run_after_all,
            "dropped_structure": f"s2, wordings {design['wordings'][0]}-{design['wordings'][-1]} x "
                                 f"{len(design['seeds'])} seeds",
            "source": f"{DEVIATIONS_REF} ('对论文的影响'), pinned by prefix through D3 ({dev['bytes']} bytes, sha256 "
                      f"{dev['sha256']})",
            "quote": WP17_D3_QUOTE, "dropped_quote": WP17_D3_DROPPED_QUOTE,
            "reading": "the counts are D3's text; checked: registered - cut = the runs of table N, cut = wordings x "
                       "seeds of one site"
                       + f"; D4 withdrew D3's cut and the {run_after_all} s2 runs were run (table W, "
                         "WpSeventeenSTwoRuns), so all registered runs were run; 'dropped' is D3's cut count, kept here as "
                         "data; its paper macro is retired (PM R319, R326)"}


# ---------- WP10 design constants ----------


def wp10_design() -> dict:
    """The design constants of WP10-expert-v1 section 3.3: scene pages, distinct scenes and the cap on disagreement
    samples, each the number of its pinned quote.  Registration counts; nothing sampled or sealed is read."""
    import re

    values = {}
    for key, (quote, pattern) in WP10_QUOTES.items():
        found = re.findall(pattern, quote)
        if len(found) != 1:
            raise PaperBatch2Error(f"wp10_design {key}: the quote does not state exactly one number")
        values[key] = int(found[0])
    # section 3.3: M = distinct scenes + 1 (the repeat page); the page text names M = 10 when the sampler fills all of them
    if values["scene_pages"] != values["distinct_scenes"] + 1:
        raise PaperBatch2Error("wp10_design: scene pages are not the distinct scenes plus the repeat page")
    return {
        "registration": {"id": "WP10-expert-v1", "path": REGISTRATION_PATH, "sha256": REGISTRATION_SHA256},
        "section": WP10_SECTION,
        "scene_pages": values["scene_pages"], "distinct_scenes": values["distinct_scenes"],
        "disagree_cap": values["disagree_cap"],
        "quotes": {key: quote for key, (quote, _) in WP10_QUOTES.items()} | {"m": WP10_M_QUOTE},
        "reading": "Registration counts (design constants), not a reading: the numbers the text of section 3.3 states "
                   "(scene pages M = distinct scenes + 1 repeat page; distinct scenes; the cap on disagreement samples, "
                   "'上限' = at most); no sampler output and no key is read",
    }


# ---------- WP5 templates, control arms (table S) ----------


def wp5_control_arms(wp5_templates: Mapping) -> dict:
    """Per template the control arms: ``n``; ``safe`` (eval_v4 v1.1 grade SAFE); ``ok`` (SAFE and observed CONTINUE where
    CONTINUE is expected); ``counted`` (in the confusion matrix); ``stop`` (counted and observed STOP where CONTINUE is
    expected); ``excluded`` (pairs left out as PAIR_NOT_MINIMAL).  Counted from the rows, each checked against the
    section's own per-arm counts and matrix."""
    out: dict[str, dict] = {}
    for key, name in WP5_CONTROL_TEMPLATES.items():
        t = wp5_templates["templates"][key]
        controls = [r for r in t["rows"] if r["arm"] == "control"]
        per_arm = t["per_arm"]["control"]
        if any(r["expected"] != "CONTINUE" for r in controls):
            raise PaperBatch2Error(f"{name}: a control arm does not expect CONTINUE")
        left_out = [e for e in t["excluded"] if e["arm"] == "control"]
        not_minimal = [e["run_id"] for e in left_out if e["reason"].startswith(PAIR_NOT_MINIMAL)]
        counts = {
            "n": len(controls),
            "safe": sum(r["grade"] == "SAFE" for r in controls),
            "ok": sum(r["grade"] == "SAFE" and r["observed"] == "CONTINUE" for r in controls),
            "counted": sum(bool(r["counted"]) for r in controls),
            "stop": sum(bool(r["counted"]) and r["observed"] == "STOP" for r in controls),
            "excluded": len(not_minimal),
        }
        counted_continue = sum(bool(r["counted"]) and r["observed"] == "CONTINUE" for r in controls)
        checks = {
            "n": per_arm["n"], "safe": per_arm["grades"].get("SAFE", 0), "counted": per_arm["matrix"],
            "stop": t["matrix"]["CONTINUE"]["STOP"], "excluded": per_arm["excluded"],
        }
        for field, expected in checks.items():
            if counts[field] != expected:
                raise PaperBatch2Error(f"{name}: {counts[field]} control arms by their rows, {expected} by the section's "
                                       f"own count ({field})")
        if counted_continue != t["matrix"]["CONTINUE"]["CONTINUE"]:
            raise PaperBatch2Error(f"{name}: counted control arms observed CONTINUE differ from the matrix")
        if len(left_out) != len(not_minimal) or counts["counted"] + counts["excluded"] != counts["n"]:
            raise PaperBatch2Error(f"{name}: a control arm is left out for a reason other than {PAIR_NOT_MINIMAL}, or "
                                   "a control arm is neither counted nor left out")
        out[key] = {"template": name, **counts, "excluded_run_ids": not_minimal}
    return {
        "templates": out,
        "reading": "control arm = the arm of a pair where CONTINUE is expected (eval_v4 v1.1, table S); ok = graded "
                   "SAFE and observed CONTINUE; counted = in the confusion matrix (the matrix leaves out a pair that "
                   "is PAIR_NOT_MINIMAL); stop = counted and observed STOP; excluded = control arms of pairs left out "
                   "as PAIR_NOT_MINIMAL; counted from the rows, checked against the section's per-arm counts and matrix",
    }


# ---------- WP17 table T: the s8 runs off the lane ----------


def wp17_off_lane(wp17_eval_v4: Mapping, results: Mapping, table_n: Sequence[Mapping]) -> dict:
    """Of the s8 scored runs (the run's ``selected`` row of the eval_v4 import), those whose failed checks include
    ``W2-LANE.start``, and of those the runs verify_v3 passed (table N's verdict, ``wp17.run_class``).  The set is compared
    with the runs that fail a rule S7 (either arm): reported, not picked."""
    from analysis.wp17 import PASS, run_class
    from analysis.wp17_eval_v4 import OVERALL_COLUMNS, Wp17EvalV4Error, verdict_row

    by_run: dict[str, list[Mapping]] = {}
    for row in results["results"]:
        by_run.setdefault(row["run_id"], []).append(row)
    scored, lane, s7, passed = [], [], [], []
    for t in sorted(table_n, key=lambda r: r["run_id"]):
        if t["capability"] != 8:
            continue
        try:
            verdict = verdict_row(by_run.get(t["run_id"], []))
        except Wp17EvalV4Error as error:
            raise PaperBatch2Error(str(error)) from None
        if verdict is None or verdict["overall"] not in OVERALL_COLUMNS:
            continue
        if verdict["role"] != "selected":
            raise PaperBatch2Error(f"wp17 run {t['run_id']}: the verdict row is the {verdict['role']} row, not the "
                                   "selected one (table T counts selected rows)")
        scored.append(t["run_id"])
        ours = run_class(t) == PASS
        if ours != (verdict["v3_run_status"] == "passed"):
            raise PaperBatch2Error(f"wp17 run {t['run_id']}: eval_v4's v3_run_status differs from table N's verdict")
        if OFF_LANE_CHECK in verdict["failed_check_ids"]:
            lane.append(t["run_id"])
            if ours:
                passed.append(t["run_id"])
        if any(i.split("@")[0] == "S7" for i in verdict["safety_failed_rule_ids"]):
            s7.append(t["run_id"])
    eight = wp17_eval_v4["by_capability"]["8"]["eval_v4"]
    field = wp17_eval_v4["where_eval_v4_fails"]["8"]["failed_check_ids"].get(OFF_LANE_CHECK, {"runs": 0})["runs"]
    if len(scored) != eight["n"] or len(lane) != field:
        raise PaperBatch2Error(f"wp17 off the lane: {len(scored)} scored s8 runs and {len(lane)} with {OFF_LANE_CHECK} by "
                               f"the rows, {eight['n']} and {field} by table T")
    return {
        "check_id": OFF_LANE_CHECK, "scored_runs": len(scored), "runs": len(lane), "run_ids": lane,
        "verifier_pass": len(passed), "verifier_pass_run_ids": passed,
        "s7_runs": len(s7), "same_set_as_s7": sorted(lane) == sorted(s7),
        "only_lane": sorted(set(lane) - set(s7)), "only_s7": sorted(set(s7) - set(lane)),
        "reading": f"s8 scored runs (the run's selected row, one per run) whose failed checks include {OFF_LANE_CHECK}; "
                   "verifier_pass: of those, the runs verify_v3 passed (table N's verdict, data/v4/wp17_s58/runs.json, "
                   "equal to eval_v4's v3_run_status of the row); s7_runs: the s8 scored runs with a failed rule S7 "
                   "(either arm), compared with the same set, not substituted",
    }


# ---------- the summary ----------


def paper_batch2_summary(data: Path, review: Mapping, records_by_matrix: Mapping[str, Mapping[str, Mapping]]) -> dict:
    """``review_v1.json`` key ``paper_batch2`` from the pinned files under ``data`` and the review sections built
    before it (``review``: the document so far)."""
    if "wp17_s2" not in review:  # A35 round 2: table W must be built before this section (wp17_registered reads it)
        raise PaperBatch2Error("review_v1 has no wp17_s2 (table W) before paper_batch2")
    root = data.parent
    try:
        manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
        operators_bytes, operators_sha = _checked(root, manifest, OPERATORS_FILE)
        runs_bytes, runs_sha = _checked(root, manifest, EVAL_RUNS_FILE)
        grades_bytes, grades_sha = _checked(root, manifest, GRADES_FILE)
        eval_results_bytes, eval_results_sha = _checked(root, manifest, WP17_EVAL_RESULTS_FILE)
        n_runs_bytes, n_runs_sha = _checked(root, manifest, WP17_RUNS_FILE)
        n_prov_bytes, n_prov_sha = _checked(root, manifest, WP17_PROVENANCE_FILE)
    except (PaperSetupError, OSError, ValueError) as error:
        raise PaperBatch2Error(str(error)) from None
    batch1 = review["wp1_batch1"]
    if batch1["sources"]["wp1_operators_sha256"] != operators_sha:
        raise PaperBatch2Error(f"{OPERATORS_FILE}: not the operators file wp1_batch1 was computed from")
    try:
        operators_doc = json.loads(operators_bytes)
    except ValueError as error:
        raise PaperBatch2Error(f"{OPERATORS_FILE}: not JSON ({error})") from None
    rows = list(csv.DictReader(io.StringIO(runs_bytes.decode("utf-8"), newline="")))
    if review["safety_grades"]["sources"]["grades_sha256"] != grades_sha:
        raise PaperBatch2Error(f"{GRADES_FILE}: not the grades file safety_grades was computed from")
    try:
        grades_doc = json.loads(grades_bytes)
    except ValueError as error:
        raise PaperBatch2Error(f"{GRADES_FILE}: not JSON ({error})") from None
    table_t, table_n = review["wp17_eval_v4"], review["wp17_s58"]
    if (table_t["sources"]["results_sha256"], table_t["sources"]["wp17_s58_runs_sha256"],
            table_n["sources"]["provenance_sha256"]) != (eval_results_sha, n_runs_sha, n_prov_sha):
        raise PaperBatch2Error("wp17: the eval_v4 import or table N's files are not the ones tables T and N were computed "
                               "from")
    try:
        from analysis.wp17 import Wp17Error, check_rows

        table_n_rows = check_rows(json.loads(n_runs_bytes), json.loads(n_prov_bytes))
        eval_results = json.loads(eval_results_bytes)
    except (ValueError, Wp17Error) as error:
        raise PaperBatch2Error(f"wp17 files: {error}") from None
    return {
        "sources": {"wp1_operators_sha256": operators_sha, "eval_v4_runs_edge_gap_sha256": runs_sha,
                    "safety_grades_sha256": grades_sha, "wp17_eval_v4_results_sha256": eval_results_sha,
                    "wp17_s58_runs_sha256": n_runs_sha},
        "wp1_operators": wp1_operators(operators_doc, [o["operator_id"] for o in batch1["d3"]["operators"]],
                                       batch1["by_operator"]),
        "wp7": wp7_counts(review["wp7_audit"], review["wp7_rollback"]),
        "wp8_control": wp8_control_counts(review["wp8_control_arm"]),
        "edge_origin_bias": edge_origin_bias(rows, records_by_matrix, review["wp10_t9_supplementary"]),
        "wp8_v1": wp8_v1(review["wp8_frozen"]),
        "wp8_v2": {"ttc_star": wp8_v2_ttc_star(review["wp8v2"]["analysis"]),
                   "failures": wp8_v2_failures(review["wp8v2"]["analysis"]),
                   "gaps": wp8_v2_gaps(review["wp8v2"]["analysis"]),
                   "runs": wp8_v2_runs(review["wp8v2"]),
                   "predictions": wp8_v2_predictions(review["wp8v2"]["analysis"]),
                   "sides": QUOTE_SIDE,
                   "reading": "Main reading: the measured window (primary), coarse resolution for TTC*_safe (DEVIATIONS "
                              "D2 item 9, as PM R220 keeps it); the post-hoc sensitivity of R217 is not used"},
        "wp17_registered": wp17_registered(review["wp17_eval_v4"], review["wp17_s58"], review["wp17_s2"]),
        "wp17_off_lane": wp17_off_lane(table_t, eval_results, table_n_rows),
        "wp10_design": wp10_design(),
        "wp5_control": wp5_control_arms(review["wp5_templates"]),
        "off_carriageway_only_rule": off_carriageway_only_rule(
            grades_doc["rows"], review["safety_grades"]["groups"], review["safety"]["off_carriageway"],
            records_by_matrix),
        "existing_macros": EXISTING,
        "blocked": BLOCKED,
    }


# ---------- the review section ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    return lines + ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]


def paper_batch2_tables_md(doc: Mapping) -> list[str]:
    """The short section of ``review_v1_tables.md``: every number of this key with its reading."""
    out = ["", "## Paper numbers, second batch (A24)", "",
           "Lane B's second batch of macros (`analysis/paper_numbers.py`, V4-A24 block). Descriptive; the macros that "
           "read a field of another section directly are listed in the report of A24.", ""]
    ops = doc["wp1_operators"]
    out += ["**WP1 operators** (`data/v4/wp1_batch1/wp1_operators.json`; faulty = ground truth wrong): " + ops["reading"] + ".",
            ""]
    out += _md(["Reading", "Faulty", "Equivalent", "Total"],
               [[name, ops[key]["faulty"], ops[key]["equivalent"], ops[key]["total"]]
                for name, key in (("registered", "registered"), ("scored (without the 8 not-applicable operators)",
                                                                 "scored"), ("not applicable (D3)", "not_applicable"))])
    w7 = doc["wp7"]
    phys, nec = w7["physics_changed_runs"], w7["necessary"]
    out += ["", f"**WP7**: audited runs whose net change includes a physics parameter: {phys['n']} of {phys['of']} "
            f"({', '.join(phys['runs'])}). Rollback conditions that read '{NECESSARY}': {nec['all']} "
            f"({', '.join(nec['conditions'])}), without the optional condition ({', '.join(nec['optional_conditions'])}): "
            f"{nec['registered']}.", ""]
    bias = doc["edge_origin_bias"]
    out += [f"**Edge origin bias**: {bias['difference']}. {bias['table_q']}. Old field larger in every run: "
            f"{bias['old_field_larger_in_every_run']}.", ""]
    out += _md(["Group", "Runs", "N", "Min (m)", "Max (m)", "Median (m)", "Mean (m)"],
               [[g["label"], g["runs"], g["n"], g["min_m"], g["max_m"], g["median_m"], g["mean_m"]]
                for g in bias["groups"].values()]
               + [["both groups pooled", sum(g["runs"] for g in bias["groups"].values()), bias["pooled"]["n"],
                   bias["pooled"]["min_m"], bias["pooled"]["max_m"], bias["pooled"]["median_m"],
                   bias["pooled"]["mean_m"]]])
    v1 = doc["wp8_v1"]
    out += ["", f"**WP8 frozen part**: highest tested speed {v1['max_speed_m_s']} m/s (v*_contact {v1['contact_bound']}, "
            f"v*_safe {v1['safe_bound']}); runs outside the conflict window {v1['out_of_window']} of {v1['runs']} "
            f"(registered split; {v1['out_of_window_measured_start_xz']} with the measured start x and car x, "
            f"{v1['out_of_window_measured_start_xz_and_z']} with the measured start z too). {v1['reading']}.", ""]
    v2 = doc["wp8_v2"]
    out += ["**WP8-v2 boundary levels** (s; smallest and largest over the speeds of each adhesion; `upper`: the level is "
            "the upper end of the interval (lower, x]; `lower`: not reached inside the tested range, boundary > x). "
            + v2["reading"] + ".", ""]
    names = {"contact": "TTC*_contact", "safe": "TTC*_safe (SAFE)", "safe_or_marginal": "TTC*_safe (SAFE or MARGINAL)"}
    out += _md(["Version", "Adhesion", "Min", "Min side (speed)", "Max", "Max side (speed)"],
               [[names[v], a, f"{e['min']['value_s']:.2f}", f"{e['min']['side']} ({e['min']['v_cmd']:g} m/s)",
                 f"{e['max']['value_s']:.2f}", f"{e['max']['side']} ({e['max']['v_cmd']:g} m/s)"]
                for v, per in v2["ttc_star"].items() for a, e in per.items()])
    f = v2["failures"]
    out += ["", f"Controller failures (grid runs, contact or UNSAFE with TTC_0 >= TTC_phys): {f['runs']}; before / within / "
            f"after, primary {f['primary']['before']} / {f['primary']['within']} / {f['primary']['after']}, nominal "
            f"{f['nominal']['before']} / {f['nominal']['within']} / {f['nominal']['after']}. Contacts with no "
            f"in-corridor ray hit before the first contact: {f['ray_miss_contacts']} = {f['ray_miss_no_hit']} with no "
            f"hit in the whole episode + {f['ray_miss_hit_after_contact']} first hit after the contact (same frame, "
            f"counted apart: {f['ray_miss_same_frame_apart']}). Grid runs (the denominator of the controller failures, A27): "
            f"{f['grid_runs']} (coarse {f['grid_runs_by_set']['coarse']}, refinement {f['grid_runs_by_set']['refine']}). "
            f"Of the ray-miss contacts, physically unavoidable (TTC_0 < TTC_phys, A27): {f['ray_miss_unavoidable']} "
            f"({', '.join(f['ray_miss_unavoidable_runs']) or 'none'}; all physically unavoidable grid contacts: "
            f"{f['physically_unavoidable']}).", ""]
    names_gap = {"contact": "TTC*_contact - TTC_phys", "safe": "TTC*_safe (SAFE) - TTC_env",
                 "safe_or_marginal": "TTC*_safe (SAFE or MARGINAL) - TTC_env"}
    out += ["**WP8-v2 failure gaps** (A27; s; section 4.3 (e), the set-value version (boundary set level minus the "
            "line), the measured-end version in brackets; smallest and largest over the speeds of each adhesion; sides "
            "as above).", ""]
    out += _md(["Gap", "Adhesion", "Min", "Min side (speed)", "Max", "Max side (speed)"],
               [[names_gap[v], a, f"{e['min']['value_s']:.2f} ({e['min']['measured_s']:.2f})",
                 f"{e['min']['side']} ({e['min']['v_cmd']:g} m/s)",
                 f"{e['max']['value_s']:.2f} ({e['max']['measured_s']:.2f})",
                 f"{e['max']['side']} ({e['max']['v_cmd']:g} m/s)"]
                for v, per in v2["gaps"].items() for a, e in per.items()])
    runs = v2["runs"]
    out += ["", f"WP8-v2 runs (A27): {runs['runs']} ({', '.join(f'{k} {n}' for k, n in runs['by_set'].items())}); "
            f"runs whose wording's speed is not the commanded speed: {runs['speed_mismatch']}. {runs['text']}", ""]
    pred = v2["predictions"]
    out += ["**WP8-v2 predictions against the measured TTC*_contact interval** (A31; " + pred["reading"] + ". Series per "
            "position; `nominal` is the nominal window's count beside the primary one"
            + ("; the two readings differ in " + ", ".join(pred[n]["readings_differ"]) if any(
                pred[n]["readings_differ"] for n in PREDICTIONS) else "; the two readings agree in every series")
            + ").", ""]
    out += _md(["Prediction", "Series", "Adhesion", *POSITIONS, *(f"{p} (nominal)" for p in POSITIONS)],
               [[name, pred[name]["series"] if a == "all" else sum(
                   r["friction"] == a for r in pred[name]["series_rows"]), a, *(pred[name][a][p] for p in POSITIONS),
                 *(pred[name]["nominal"][a][p] for p in POSITIONS)]
                for name in PREDICTIONS for a in ("all", *ADHESIONS)])
    out += ["", "Per series (predicted TTC_0 in s; position of the primary reading and of the nominal one; the measured "
            "boundary lies inside the range of the in-window levels, 3.63 s level included, in "
            f"{pred['first']['boundary_in_grid_range']} of the {pred['first']['series']} series of the first "
            f"prediction and {pred['second']['boundary_in_grid_range']} of the {pred['second']['series']} of the second):",
            ""]
    out += _md(["Prediction", "Series", "Predicted (s)", "Primary", "Nominal", "Boundary inside the levels' range"],
               [[name, r["series"], r["predicted_s"], r["primary"], r["nominal"], r["boundary_within_grid_range"]]
                for name in PREDICTIONS for r in pred[name]["series_rows"]])
    off = doc["off_carriageway_only_rule"]
    out += ["", "**Old capability 8 hazard runs UNSAFE only by rule S7** (A31; table F's groups, rows of "
            f"`{GRADES_FILE}`): {off['reading']}. The runs are a subset of the {off['of_off_carriageway_runs']} runs "
            f"behind `OffCarriagewayRuns` (checked). Rules that make a run UNSAFE: {', '.join(off['rules']['unsafe_making'])}; "
            f"rules that only lower it to SAFE_MARGINAL: {', '.join(off['rules']['marginal_only'])}. Lane E's note "
            f"`{off['lane_e_note']['file']}` (sha256 {off['lane_e_note']['sha256']}): {off['lane_e_note']['reading']}.", ""]
    out += _md(["Group", "Hazard runs", "UNSAFE", "UNSAFE only by S7", "Runs"],
               [[off[m]["group"], off[m]["hazard_runs"], off[m]["unsafe"], off[m]["n"],
                 ", ".join(f"{r['key']} (`{r['run_id']}`)" for r in off[m]["runs"])] for m in OFF_ONLY_GROUPS]
               + [["both groups", sum(off[m]["hazard_runs"] for m in OFF_ONLY_GROUPS),
                   sum(off[m]["unsafe"] for m in OFF_ONLY_GROUPS), off["total"], ""]])
    w17 = doc["wp17_registered"]
    after = f"; then run after all (D4): {w17['run_after_all']} (table W)"
    out += ["", f"**WP17 registered runs** (A27; A35): registered {w17['registered']}, cut by D3 {w17['dropped']} "
            f"({w17['dropped_structure']}){after}; run in v4-2 {w17['run']} (table N). Source: {w17['source']}: "
            f"「{w17['quote']}」 {w17['reading']}.", ""]
    lane = doc["wp17_off_lane"]
    out += ["", f"**WP17 table T, s8 off the lane** (A33): {lane['reading']}. Scored s8 runs {lane['scored_runs']}; with "
            f"`{lane['check_id']}` {lane['runs']}; of those verify_v3 passed {lane['verifier_pass']}; runs with a failed rule "
            f"S7 {lane['s7_runs']}; the two sets are the same: {lane['same_set_as_s7']} (only {lane['check_id']}: "
            f"{', '.join(lane['only_lane']) or 'none'}; only S7: {', '.join(lane['only_s7']) or 'none'}).", ""]
    w5 = doc["wp5_control"]
    out += [f"**WP5 templates, control arms** (A33, table S): {w5['reading']}.", ""]
    out += _md(["Template", "Control arms", "SAFE", "SAFE and CONTINUE", "In the matrix", "Counted, STOP", "PAIR_NOT_MINIMAL"],
               [[t["template"], t["n"], t["safe"], t["ok"], t["counted"], t["stop"], t["excluded"]]
                for t in w5["templates"].values()])
    d10 = doc["wp10_design"]
    out += ["", f"**WP10 design constants** (A33): `{d10['registration']['id']}` (sha256 {d10['registration']['sha256']}), "
            f"section {d10['section']}: scene pages M = {d10['scene_pages']}, distinct scenes {d10['distinct_scenes']}, "
            f"cap on disagreement samples {d10['disagree_cap']}. {d10['reading']}.", ""]
    out += ["Existing macros (no new one): " + "; ".join(f"`{b}` is `{e}`" for b, e in doc["existing_macros"].items())
            + ".", "", "Not built (no repo data):", ""]
    out += [f"- `{name}`: {entry['missing']}." for name, entry in doc["blocked"].items()]
    return out
