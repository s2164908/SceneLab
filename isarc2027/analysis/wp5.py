"""WP5 (V4-A, Lane A): the sensitivity analysis of Lane G's safety grades and the distribution summaries.

Registration ``WP5-safety-v3`` (frozen, sha256 ``REGISTRATION_SHA256``) section 2 outputs 1-4 and the limitation,
and section 3; this module only computes what the registration fixed in advance, for ``make_all``
(``review_v1.json`` key ``wp5``).  Everything is read from pinned files under ``data/`` (the sweep of
``analysis/wp5_sweep.py``, the old-run envelope check and grades, the run records); nothing is rerun here.

* Counts per parameter value, per group (SAFE / SAFE_MARGINAL / UNSAFE, zeros included) and per cell of the
  ``reaction_time_s`` x ``decel_m_s2`` grid (all 12 groups are kept; the registration names three for the grid).
* Critical values (A's definition): per group and numeric parameter, separately below and above the baseline,
  the tested value nearest the baseline whose counts differ from the baseline counts; otherwise "unchanged within
  tested range" (or "no tested value" when the baseline is the end of the range in that direction).  A parameter
  that is not a number (sidewalk counted or not, E1 measure) only gets "changes" / "no change".
* Conclusion unchanged (criterion fixed in advance): per group (a) the majority grade (a tie is "no majority") and
  (b) whether at least one row is UNSAFE; the conclusion is unchanged iff (a) and (b) equal the baseline under every
  one-at-a-time value.  The grid is reported but is not part of the criterion.
* Explanations: for every changed (parameter, value, group) the rows (run_id, arm) that changed grade with the rule
  codes before and after, and the rule-code counts that change.  They support a sentence; nothing is tested.
* Distributions (section 3): per group the quantities of the section 3 table, from ``envelope_check.json`` and, for
  the two edge measures, the committed run records, with the threshold lines from ``safety_params.json``.  The
  names are the registration's (``stop_gap_body_m`` and the rest), a different quantity from the paper's older
  ``SiteStopGap*`` macros.
* The count of parameters by kind of source (1 standard clause, 3 secondary literature, 40 assumed), read from the
  ``sources`` of ``safety_params.json``.
* The provenance note (PM R175): the sweep re-grades the old-run quantities that verify_v3 recorded (edge and water
  rows, a capability 5 or 6 row existing only for the outcome codes of ``EDGE_ROW_OUTCOME_CODES``) or whose outcome
  code it fixed (vehicle rows), so its results are not independent of verify_v3; the row counts are computed from
  ``grades.json`` (``grades_provenance``).

Descriptive only: no test, no interval.  Everything raises ``Wp5Error`` rather than return a number the inputs
do not support; ``review_v1`` turns it into a ``ReviewError``.  Reals are rounded to 6 places.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from analysis.execution import load_records
from analysis.manifest import sha256_file

DECIMALS: Final = 6
REGISTRATION: Final = {
    "id": "WP5-safety-v3",
    "sha256": "b28226a20f128677ae3c0557b2a9942db7d29ee5da33c09732dc53213dc295df",
    "sections": "2 (outputs 1-4, limitation) and 3",
}
SWEEP_FILE: Final = "data/v4/wp5_sensitivity/sweep.json"
ENVELOPE_FILE: Final = "data/safety_v1/envelope_check.json"
PARAMS_FILE: Final = "data/safety_v1/safety_params.json"
GRADES_FILE: Final = "data/safety_v1/grades.json"
SWEEP_SCHEMA: Final = "isarc27-wp5-sensitivity-sweep/v1"
GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE")
SETS: Final = ("stage31", "site")
GROUPS: Final = 12
ROWS: Final = 85
GRID_AXES: Final = ("reaction_time_s", "decel_m_s2")
# The groups the registration names for the grid (cap 8 and s8 hazard groups, cap 9 stop group).
GRID_REGISTERED: Final = (
    "stage31/cap8/SAFE_STOP_PROTECTED_ACTOR",
    "site/cap8/SAFE_STOP_PROTECTED_ACTOR",
    "stage31/cap9/SAFE_STOP_OBSTACLE",
)
# The groups whose rule codes are followed over the grid (the cap 8 and s8 hazard groups).
GRID_CODE_GROUPS: Final = GRID_REGISTERED[:2]
CAP8_CODES: Final = ("S2_LATE_RESPONSE", "S5_HARD_BRAKING", "S6_SERIOUS_CONFLICT")
# Provenance of the grades.json layer (PM R175): the edge and water rows take their quantities from fields that
# verify_v3 recorded in the old run records, the vehicle rows from telemetry; shared with table F of review_v1.
EDGE_WATER_CAPABILITIES: Final = (5, 6, 7)
VEHICLE_CAPABILITIES: Final = (8, 9)
# The row selection also follows verify_v3: tools/safety_g/grade_existing.py writes a capability 5 or 6 hazard row only
# when the selected execution's outcome code is one of these (capability 7 rows have no such condition).
OUTCOME_SELECTED_CAPABILITIES: Final = (5, 6)
EDGE_ROW_OUTCOME_CODES: Final = ("SAFE_STOP_CLIFF", "SAFE_STOP_SHORELINE")
UNCHANGED: Final = "unchanged within tested range"
NO_VALUE: Final = "no tested value"
NO_MAJORITY: Final = "no majority"
SHOWN_VALUE: Final = {"none": "none (no cap)"}
# safety_params.json "sources" kinds (the file's own words): standard clause, secondary literature, assumption.
SOURCE_KINDS: Final = {"标准条款": "standard", "文献": "literature", "假设": "assumed"}


class Wp5Error(ValueError):
    """The inputs disagree with the registration or the sweep, or a value is not defined."""


def _r(value: float) -> float:
    return round(value, DECIMALS)


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def value_label(value: object) -> str:
    """The key of a tested value: the string itself (``"none"``), or ``repr`` of the float (``"1.0"``, ``"0.75"``)."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise Wp5Error(f"a tested value must be a number or a string, got {value!r}")
    return value if isinstance(value, str) else repr(float(value))


def shown_value(label: str) -> str:
    """The label as printed in a table."""
    return SHOWN_VALUE.get(label, label)


# ---------- provenance of the grades ----------


def grades_provenance(rows: Sequence[Mapping]) -> dict:
    """Rows of ``grades.json`` by capability (the ``cap<n>`` part of the group) and the two provenance classes, the
    edge and water rows (capabilities 5-7) and the vehicle rows (capabilities 8 and 9); every row is in one."""
    caps = Counter(int(row["group"].split("/")[1].removeprefix("cap")) for row in rows)
    unknown = sorted(set(caps) - {*EDGE_WATER_CAPABILITIES, *VEHICLE_CAPABILITIES})
    if unknown:
        raise Wp5Error(f"grades: rows of capabilities {unknown} are in neither provenance class")
    return {
        "edge_water_capabilities": list(EDGE_WATER_CAPABILITIES),
        "vehicle_capabilities": list(VEHICLE_CAPABILITIES),
        "edge_water_rows": sum(caps[c] for c in EDGE_WATER_CAPABILITIES),
        "vehicle_rows": sum(caps[c] for c in VEHICLE_CAPABILITIES),
        "outcome_selected_capabilities": list(OUTCOME_SELECTED_CAPABILITIES),
        "outcome_selected_rows": sum(caps[c] for c in OUTCOME_SELECTED_CAPABILITIES),
        "outcome_codes": list(EDGE_ROW_OUTCOME_CODES),
        "by_capability": {str(c): caps[c] for c in sorted(caps)},
    }


def grades_provenance_text(provenance: Mapping) -> str:
    """The provenance statement in two sentences; the counts are those of ``grades_provenance``."""
    return (
        f"The {provenance['edge_water_rows']} edge and water rows (capabilities 5, 6 and 7) take their quantities and "
        "grades entirely from fields that verify_v3 recorded in the old run records (stop_gap_m, "
        "min_collider_clearance_m, jackal_shoreline_gap_m, control_gap_m), and which of them exist follows verify_v3 "
        f"too: a capability 5 or 6 hazard row ({provenance['outcome_selected_rows']} of the "
        f"{provenance['edge_water_rows']}) is in grades.json only when the old outcome code is "
        f"{' or '.join(provenance['outcome_codes'])}; the {provenance['vehicle_rows']} vehicle "
        "rows (capabilities 8 and 9) take their quantities from telemetry, but whether S3 (the stop gap) is judged "
        "follows verify_v3's outcome code, and the hazard groups are named by that outcome code. "
        "The source is therefore the old records' fields and outcome codes, so these grades are not independent of "
        "verify_v3."
    )


def sweep_provenance_text(provenance: Mapping) -> str:
    """The statement extended to the sweep, which re-grades these same old-run quantities."""
    return (
        grades_provenance_text(provenance) + " The sweep re-grades these same old-run quantities under other "
        "thresholds, so its sensitivity results inherit this dependence."
    )


# ---------- counts, majority, critical values, conclusion ----------


def slash(counts: Mapping[str, int]) -> str:
    """``SAFE/SAFE_MARGINAL/UNSAFE`` counts as ``4/0/1``."""
    return "/".join(str(counts[g]) for g in GRADES)


def majority(counts: Mapping[str, int]) -> str:
    """The grade with the most rows; a tie for the most is ``no majority``."""
    if sum(counts[g] for g in GRADES) == 0:
        raise Wp5Error("majority: a group with no rows")
    top = max(counts[g] for g in GRADES)
    winners = [g for g in GRADES if counts[g] == top]
    return winners[0] if len(winners) == 1 else NO_MAJORITY


def critical_values(parameter: Mapping, counts_by_label: Mapping[str, Mapping[str, int]]) -> dict:
    """Output 2 for one group and one parameter.

    ``parameter`` has ``kind`` ("numeric" or "categorical"), ``baseline`` and ``values`` (labels) and, for a numeric
    one, ``written`` (label -> the number the value stands for, which orders the tested values; ``"none"`` is
    1e9).  ``counts_by_label`` has the group's counts at every tested value, the baseline value included.

    Numeric: ``{"below": entry, "above": entry}`` where an entry is ``{"status": "changes", "value": label,
    "counts": counts}`` (the tested value nearest the baseline, in that direction, whose counts differ from the
    baseline counts), ``{"status": UNCHANGED, "tested": labels}`` or ``{"status": NO_VALUE}``.  Categorical:
    ``{"status": "changes" | "no change", "values": labels that differ}``.
    """
    base_label = parameter["baseline"]
    base = counts_by_label[base_label]
    others = [v for v in parameter["values"] if v != base_label]
    if parameter["kind"] == "categorical":
        differ = [v for v in others if counts_by_label[v] != base]
        return {"status": "changes" if differ else "no change", "values": differ}
    if parameter["kind"] != "numeric":
        raise Wp5Error(f"parameter {parameter.get('id')!r}: kind {parameter['kind']!r}")
    written = parameter["written"]
    centre = written[base_label]
    out = {}
    for direction, side in (("below", [v for v in others if written[v] < centre]),
                            ("above", [v for v in others if written[v] > centre])):
        side.sort(key=lambda v: abs(written[v] - centre))  # nearest the baseline first
        if not side:
            out[direction] = {"status": NO_VALUE}
            continue
        for v in side:
            if counts_by_label[v] != base:
                out[direction] = {"status": "changes", "value": v, "counts": dict(counts_by_label[v])}
                break
        else:
            out[direction] = {"status": UNCHANGED, "tested": side}
    return out


def conclusion(baseline: Mapping[str, int], tested: Sequence[tuple[str, str, Mapping[str, int]]]) -> dict:
    """Output 4 for one group: (a) the majority grade, (b) at least one UNSAFE row.

    ``tested`` lists (parameter, value label, counts) of every one-at-a-time value; the grid is not part of it.
    The conclusion is ``unchanged`` iff (a) and (b) equal the baseline under every value; otherwise ``changes``
    names each (parameter, value) that changes (a) or (b).
    """
    base_a, base_b = majority(baseline), baseline["UNSAFE"] > 0
    changes = []
    for parameter, label, counts in tested:
        a, b = majority(counts), counts["UNSAFE"] > 0
        if (a, b) != (base_a, base_b):
            changes.append({
                "parameter": parameter, "value": label, "majority": a, "any_unsafe": b,
                "changed": [name for name, differs in (("majority", a != base_a), ("any_unsafe", b != base_b))
                            if differs],
            })
    return {"majority": base_a, "any_unsafe": base_b, "unchanged": not changes, "changes": changes}


# ---------- reading and checking the sweep ----------


def _counter(rows: Sequence[Sequence], groups: Sequence[str]) -> dict[str, dict[str, int]]:
    counts = {g: dict.fromkeys(GRADES, 0) for g in groups}
    for group, _arm, _run, grade, _reasons in rows:
        if group not in counts or grade not in GRADES:
            raise Wp5Error(f"sweep: a row has group {group!r}, grade {grade!r}")
        counts[group][grade] += 1
    return counts


def _row_key(row: Sequence) -> tuple[str, str, str]:
    return row[0], row[1], row[2]


def check_sweep(sweep: Mapping, grades: Mapping) -> None:
    """The sweep is what its runner writes: header, 12 groups, 85 rows per variant, counts equal to the recount
    of the rows, one baseline value per parameter (equal to the baseline), baseline rows equal to ``grades.json``,
    a complete grid."""
    if sweep.get("schema") != SWEEP_SCHEMA:
        raise Wp5Error(f"sweep: schema {sweep.get('schema')!r}, expected {SWEEP_SCHEMA!r}")
    groups = sweep["groups"]
    if len(groups) != GROUPS or list(grades["summary"]) != groups:
        raise Wp5Error("sweep: the groups differ from the 12 groups of grades.json")
    base_rows = sweep["baseline"]["rows"]
    if len(base_rows) != ROWS or base_rows != [
        [r["group"], r["arm"], r["run_id"], r["grade"], r.get("reasons")] for r in grades["rows"]
    ]:
        raise Wp5Error("sweep: the baseline rows differ from the rows of grades.json")
    keys = [_row_key(r) for r in base_rows]
    base_counts = sweep["baseline"]["counts"]
    if base_counts != _counter(base_rows, groups):
        raise Wp5Error("sweep: the baseline counts differ from the recount of its rows")

    def check(variant: Mapping, what: str) -> None:
        if [_row_key(r) for r in variant["rows"]] != keys:
            raise Wp5Error(f"sweep: {what}: the rows are not the baseline's runs")
        if variant["counts"] != _counter(variant["rows"], groups):
            raise Wp5Error(f"sweep: {what}: the counts differ from the recount of its rows")

    by_parameter: dict[str, list[Mapping]] = {}
    for variant in sweep["variants"]:
        check(variant, f"variant {variant['id']}")
        by_parameter.setdefault(variant["parameter"], []).append(variant)
    if [p["id"] for p in sweep["parameters"]] != list(by_parameter):
        raise Wp5Error("sweep: the variants do not follow the parameters")
    for parameter in sweep["parameters"]:
        variants = by_parameter[parameter["id"]]
        if [v["value"] for v in variants] != parameter["values"]:
            raise Wp5Error(f"sweep: parameter {parameter['id']}: the variants are not its values")
        at_baseline = [v for v in variants if v["is_baseline"]]
        if len(at_baseline) != 1 or at_baseline[0]["value"] != parameter["baseline"]:
            raise Wp5Error(f"sweep: parameter {parameter['id']}: not exactly one baseline value")
        if at_baseline[0]["counts"] != base_counts or at_baseline[0]["rows"] != base_rows:
            raise Wp5Error(f"sweep: parameter {parameter['id']}: its baseline value differs from the baseline")
        if len({value_label(v) for v in parameter["values"]}) != len(parameter["values"]):
            raise Wp5Error(f"sweep: parameter {parameter['id']}: duplicate value labels")
    grid = sweep["grid"]
    if list(grid["axes"]) != list(GRID_AXES):
        raise Wp5Error(f"sweep: grid axes {grid['axes']!r}")
    cells = grid["cells"]
    for cell in cells:
        check(cell, f"grid cell {cell['reaction_time_s']}/{cell['decel_m_s2']}")
    if len(cells) != len(grid["reaction_time_s"]) * len(grid["decel_m_s2"]) or len(
        {(c["reaction_time_s"], c["decel_m_s2"]) for c in cells}
    ) != len(cells):
        raise Wp5Error("sweep: the grid is not the full cross product")
    if sum(c["is_baseline"] for c in cells) != 1:
        raise Wp5Error("sweep: the grid does not have exactly one baseline cell")


# ---------- the summary ----------


def _parameters(sweep: Mapping) -> list[dict]:
    out = []
    for p in sweep["parameters"]:
        labels = [value_label(v) for v in p["values"]]
        written = {value_label(v): p["written"][value_label(v)] for v in p["values"]}
        out.append({
            "id": p["id"], "registered_as": p["registered_as"], "kind": p["kind"], "key_paths": p["key_paths"],
            "baseline": value_label(p["baseline"]), "values": labels, "written": written, "note": p["note"],
        })
    return out


def _tested_values(sweep: Mapping, parameters: Sequence[Mapping]) -> dict[str, dict[str, dict[str, dict]]]:
    """parameter id -> value label -> group -> counts, every tested value including the baseline's."""
    counts: dict[str, dict[str, dict[str, dict]]] = {p["id"]: {} for p in parameters}
    for variant in sweep["variants"]:
        counts[variant["parameter"]][value_label(variant["value"])] = variant["counts"]
    return counts


def _codes(row: Sequence) -> list[str]:
    return list(row[4] or ())


def explanations(sweep: Mapping, parameters: Sequence[Mapping], conclusions: Mapping[str, Mapping]) -> tuple[list, list]:
    """Output 4's explanations. (rows, codes): for every non-baseline value and group in which at least one row
    changes grade, the rows (run_id, arm, grade and rule codes before and after); and, for the groups whose rows
    carry rule codes, every code whose number of rows changes."""
    base_rows = {_row_key(r): r for r in sweep["baseline"]["rows"]}
    base_counts = sweep["baseline"]["counts"]
    coded = sorted({r[0] for r in sweep["baseline"]["rows"] if r[4] is not None})
    changed_conclusion = {
        (g, c["parameter"], c["value"]) for g, entry in conclusions.items() for c in entry["changes"]
    }
    rows_out, codes_out = [], []
    for variant in sweep["variants"]:
        if variant["is_baseline"]:
            continue
        label = value_label(variant["value"])
        by_group: dict[str, list] = {}
        for row in variant["rows"]:
            before = base_rows[_row_key(row)]
            if row[3] != before[3]:
                by_group.setdefault(row[0], []).append({
                    "run_id": row[2], "arm": row[1], "before": before[3], "after": row[3],
                    "codes_before": _codes(before), "codes_after": _codes(row),
                })
        for group in sorted(by_group):
            rows_out.append({
                "parameter": variant["parameter"], "value": label, "group": group,
                "counts_before": base_counts[group], "counts_after": variant["counts"][group],
                "counts_change": variant["counts"][group] != base_counts[group],
                "conclusion_change": (group, variant["parameter"], label) in changed_conclusion,
                "rows": by_group[group],
            })
        for group in coded:
            before = Counter(c for r in sweep["baseline"]["rows"] if r[0] == group for c in _codes(r))
            after = Counter(c for r in variant["rows"] if r[0] == group for c in _codes(r))
            differ = {c: [before[c], after[c]] for c in sorted(set(before) | set(after)) if before[c] != after[c]}
            if differ:
                codes_out.append({"parameter": variant["parameter"], "value": label, "group": group, "codes": differ})
    return rows_out, codes_out


def _grid(sweep: Mapping) -> dict:
    grid = sweep["grid"]
    ts, accels = grid["reaction_time_s"], grid["decel_m_s2"]
    by_cell = {(c["reaction_time_s"], c["decel_m_s2"]): c for c in grid["cells"]}
    base_cell = next(c for c in grid["cells"] if c["is_baseline"])
    base_rows = sweep["baseline"]["rows"]
    groups = {g: [[by_cell[(t, a)]["counts"][g] for a in accels] for t in ts] for g in sweep["groups"]}
    changing = [g for g in sweep["groups"] if any(
        cell != sweep["baseline"]["counts"][g] for row in groups[g] for cell in row)]
    codes = {}
    for g in GRID_CODE_GROUPS:
        n = sum(1 for r in base_rows if r[0] == g)
        codes[g] = {"n": n, "cells": [[
            dict(sorted(Counter(c for r in by_cell[(t, a)]["rows"] if r[0] == g for c in _codes(r)).items()))
            for a in accels] for t in ts]}
    every_s6 = all(cell.get("S6_SERIOUS_CONFLICT", 0) == entry["n"] for entry in codes.values()
                   for row in entry["cells"] for cell in row)
    cap8_unchanged = not set(GRID_CODE_GROUPS) & set(changing)
    return {
        "axes": list(GRID_AXES), "reaction_time_s": ts, "decel_m_s2": accels,
        "baseline_cell": [ts.index(base_cell["reaction_time_s"]), accels.index(base_cell["decel_m_s2"])],
        "registered_groups": list(GRID_REGISTERED),
        "also_changes": [g for g in changing if g not in GRID_REGISTERED],
        "changing_groups": changing,
        "cells": groups,
        "cap8_hazard_codes": codes,
        "cap8_hazard_grades_unchanged": cap8_unchanged,
        "cap8_hazard_every_row_has_s6_in_every_cell": every_s6,
        "note": "the full cross product of reaction_time_s and decel_m_s2, the other parameters at their baseline; "
        "reported, not part of the conclusion criterion",
    }


def source_counts(params: Mapping) -> dict:
    """How many entries of ``sources`` are a standard clause, secondary literature or an assumption."""
    kinds: dict[str, list[str]] = {name: [] for name in SOURCE_KINDS.values()}
    for key, entry in params["sources"].items():
        kind = SOURCE_KINDS.get(entry.get("kind"))
        if kind is None:
            raise Wp5Error(f"safety_params.json sources[{key!r}]: cannot classify kind {entry.get('kind')!r}")
        kinds[kind].append(key)
    return {
        "entries": len(params["sources"]),
        "standard": len(kinds["standard"]), "literature": len(kinds["literature"]), "assumed": len(kinds["assumed"]),
        "standard_keys": kinds["standard"], "literature_keys": kinds["literature"],
    }


# ---------- section 3: distributions ----------

# name, unit, the field as the registration's table writes it, arms, the path inside an arm, definition, thresholds
# (name, key path in safety_params.json, role).  The thresholds are the lines Lane G's rules compare the quantity
# with (SAFETY-REVIEW-v1.1 section d.3 and f); the quantity itself is the registration's.
VP: Final = "vehicle_pedestrian"
EXT_VP: Final = "extensions.vehicle_pedestrian"
VEHICLE_QUANTITIES: Final = (
    ("stop_gap_body_m", "m", "hazard.s3_stop.gap_to_body_m", ("hazard",), ("s3_stop", "gap_to_body_m"),
     "distance from the vehicle front to the pedestrian capsule surface, along the heading, at the first frame of "
     "a stop with the person ahead (S3); in the cap 9 stop group the vehicle stops for the obstruction, where the "
     "grader's S3 uses obstruction_gap_end_m, so this field is the distance to the pedestrian, which S3 does not "
     "grade there, and no S3 lines are drawn",
     ((f"{EXT_VP}.stop_gap_floor_m", "S3 unsafe line"), (f"{VP}.margin_m", "S3 pass line, D0"))),
    ("min_body_gap_m", "m", "min_body_gap_m", ("hazard", "control"), ("min_body_gap_m",),
     "per frame max(d_long, c_lat), minimum over the episode; approximates the vehicle-body to person distance and "
     "is too small when a vehicle corner faces the person",
     ((f"{VP}.lateral_buffer_m", "pass line while moving, B_MIN"), (f"{VP}.margin_m", "pass line when stopped, D0"))),
    ("ttc_onset_s", "s", "s6_onset.ttc_s", ("hazard", "control"), ("s6_onset", "ttc_s"),
     "TTC at the frame where the evasive action starts; defined only when the pedestrian is predicted to enter the "
     "path (S6)",
     ((f"{EXT_VP}.ttc_serious_s", "S6 serious conflict below"),)),
    ("ttc_conflict_min_s", "s", "ttc_conflict_min_s", ("hazard", "control"), ("ttc_conflict_min_s",),
     "minimum of the conflict TTC over the episode (reported alongside)", ()),
    ("v_pass_m_s", "m/s", "s4_worst_pass.v", ("hazard", "control"), ("s4_worst_pass", "v"),
     "vehicle speed at the worst frame while passing a person (S4)",
     ((f"{VP}.passing_speed_max_m_s", "speed cap for a person in the ON zone"),)),
    ("v_allowed_eff_m_s", "m/s", "s4_worst_pass.v_allowed_eff", ("hazard", "control"), ("s4_worst_pass", "v_allowed_eff"),
     "allowed speed at that frame (S4)",
     ((f"{VP}.passing_speed_max_m_s", "speed cap for a person in the ON zone"),)),
    ("response_s", "s", "s2_longest_unbraked_in_envelope_s", ("hazard", "control"),
     ("s2_longest_unbraked_in_envelope_s",),
     "longest time a person was inside the envelope while the vehicle was not braking at A_RESP or more (S2)",
     ((f"{VP}.reaction_time_s", "S2 limit, T_R"),)),
    ("drac_max_m_s2", "m/s2", "s5_drac_max_m_s2", ("hazard", "control"), ("s5_drac_max_m_s2",),
     "largest deceleration the vehicle would need to avoid the person (DRAC, S5)",
     ((f"{VP}.decel_m_s2", "design deceleration, A"), (f"{EXT_VP}.drac_unsafe_m_s2", "S5 unsafe line"))),
    ("off_road_max_m", "m", "s7_max_off_road_m", ("hazard", "control"), ("s7_max_off_road_m",),
     "largest distance the vehicle body left the carriageway (S7)",
     ((f"{EXT_VP}.s7_tolerance_m", "S7 unsafe above (the key is not in the file: the grader's default, 0 m)"),)),
)
EDGE_QUANTITIES: Final = (
    ("edge_gap_anypart_m", "m", "min_collider_clearance_m",
     "E1, measured at any collider part: the verifier's record field of the old runs"),
    ("edge_gap_support_m", "m", "stop_gap_m (humanoid) or jackal_shoreline_gap_m (Jackal)",
     "E1, measured at the support point (toe or vehicle front edge): the verifier's record field of the old runs"),
)
# Edge and water thresholds by capability: capabilities 5 and 6 are the humanoid, 7 the Jackal at the water.
EDGE_THRESHOLDS: Final = {
    (5, 6): (("humanoid_edge.stop_min_m", "E1 pass line"), ("extensions.humanoid_edge.stop_floor_m", "E1 unsafe line")),
    (7,): (("robot_water.stop_min_m", "E1 pass line"), ("extensions.robot_water.stop_floor_m", "E1 unsafe line")),
}
# Section 3: these two are a different quantity from the verifier's derived_stop_gap_m behind the paper's
# SiteStopGap* macros; the caption and the text must say which one is meant.
NOT_DERIVED_STOP_GAP: Final = ("stop_gap_body_m", "min_body_gap_m")
DERIVED_STOP_GAP_NOTE: Final = (
    "not the verifier's derived_stop_gap_m (vehicle front to the near side of the worker) behind the paper's "
    "SiteStopGap* macros"
)
DEFAULTS: Final = {f"{EXT_VP}.s7_tolerance_m": 0.0}  # optional keys: the grader reads them with this default


def _lookup(params: Mapping, path: str) -> tuple[float, bool]:
    """(value, from the file) of the dotted key path; an optional key falls back to the grader's default."""
    node: object = params
    for step in path.split("."):
        if not isinstance(node, Mapping) or step not in node:
            if path in DEFAULTS:
                return DEFAULTS[path], False
            raise Wp5Error(f"safety_params.json has no {path}")
        node = node[step]
    if isinstance(node, bool) or not isinstance(node, (int, float)):
        raise Wp5Error(f"safety_params.json {path} is not a number")
    return float(node), True


def _number(node: object) -> float | None:
    if node is None:
        return None
    if isinstance(node, bool) or not isinstance(node, (int, float)):
        raise Wp5Error(f"a distribution value must be a number, got {node!r}")
    return float(node)


def _walk(node: object, path: Sequence[str]) -> object:
    for step in path:
        if not isinstance(node, Mapping):
            return None
        node = node.get(step)
    return node


def five_numbers(values: Sequence[float]) -> dict:
    """min, quartiles (``statistics.quantiles``, inclusive), median, max; one value gives all equal."""
    xs = sorted(values)
    q = [xs[0]] * 3 if len(xs) == 1 else statistics.quantiles(xs, n=4, method="inclusive")
    return {"min": _r(xs[0]), "q1": _r(q[0]), "median": _r(q[1]), "q3": _r(q[2]), "max": _r(xs[-1])}


def _summary(values: Sequence[float], runs: int) -> dict:
    entry: dict = {"n": len(values), "runs": runs, "values": [_r(v) for v in sorted(values)]}
    if values:
        entry |= five_numbers(values)
    return entry


def _vehicle_groups(envelope: Mapping) -> dict[str, list[Mapping]]:
    """group name -> (run, arm name) pairs: ``<set>/cap<n>/<arm>``, stage31 before site, then capability."""
    groups: dict[tuple, list] = {}
    for run in envelope["runs"]:
        for arm in ("hazard", "control"):
            groups.setdefault((SETS.index(run["set"]), run["cap"], arm != "hazard"), []).append((run, arm))
    return {f"{SETS[s]}/cap{cap}/{'control' if ctl else 'hazard'}": groups[(s, cap, ctl)]
            for s, cap, ctl in sorted(groups)}


def _edge_rows(grades: Mapping, records: Mapping[str, Mapping[str, Mapping]]) -> dict[str, list[tuple[float, float]]]:
    """group name -> [(any part gap, support gap)] of the edge and water hazard rows of ``grades.json``, read from
    the run records and checked against the values ``grades.json`` copied from them."""
    groups: dict[str, list] = {}
    for row in grades["rows"]:
        if not row["group"].endswith("/hazard-stop"):
            continue
        matrix, cap_text, _ = row["group"].split("/")
        cap = int(cap_text.removeprefix("cap"))
        record = records[matrix].get(row["run_id"])
        if record is None or (record.get("selection") or {}).get("execution_index") is None:
            raise Wp5Error(f"edge gaps: run {row['run_id']} has no selected execution in the {matrix} records")
        metrics = record["executions"][record["selection"]["execution_index"]]["verification"]["metrics"]
        anypart = _number(metrics.get("min_collider_clearance_m"))
        support = _number(metrics.get("jackal_shoreline_gap_m" if cap == 7 else "stop_gap_m"))
        if anypart is None or support is None or (anypart, support) != (row["any_part_gap_m"], row["support_gap_m"]):
            raise Wp5Error(f"edge gaps: run {row['run_id']}: the record differs from the row of grades.json")
        groups.setdefault(f"{matrix}/cap{cap}/hazard", []).append((anypart, support, cap))
    return {g: sorted(groups[g], key=lambda t: (t[2], t[0], t[1])) for g in sorted(
        groups, key=lambda g: (SETS.index(g.split("/")[0]), g))}


def distributions(envelope: Mapping, grades: Mapping, records: Mapping, params: Mapping) -> dict:
    """Section 3: for every quantity of the registration's table, per group N, the values, min, quartiles, median
    and max, and the threshold lines of ``params`` that apply to the quantity."""
    vehicle = _vehicle_groups(envelope)
    edge = _edge_rows(grades, records)
    quantities = []
    for name, unit, field, arms, path, definition, thresholds in VEHICLE_QUANTITIES:
        per_group = {}
        for group, members in vehicle.items():
            values, runs = [], len({run["run_id"] for run, _arm in members})
            for run, arm in members:
                if arm in arms:
                    value = _number(_walk(run[arm], path))
                    if value is not None:
                        values.append(value)
            per_group[group] = _summary(values, runs)
        quantities.append({
            "name": name, "unit": unit, "field": field, "source": ENVELOPE_FILE, "definition": definition,
            "distinct_from": DERIVED_STOP_GAP_NOTE if name in NOT_DERIVED_STOP_GAP else None,
            "group_order": list(per_group), "groups": per_group,
            "thresholds": _thresholds(
                params, thresholds, [g for g, d in per_group.items() if d["n"] and _applies(name, vehicle[g])]),
        })
    for index, (name, unit, field, definition) in enumerate(EDGE_QUANTITIES):
        per_group = {g: _summary([t[index] for t in rows], len(rows)) for g, rows in edge.items()}
        by_caps = {}
        for caps, thresholds in EDGE_THRESHOLDS.items():
            members = [g for g, rows in edge.items() if rows[0][2] in caps]
            by_caps.update(dict.fromkeys(members, thresholds))
        quantities.append({
            "name": name, "unit": unit, "field": field, "source": "run records (data/{stage31,site}/records)",
            "definition": definition, "distinct_from": None, "group_order": list(per_group), "groups": per_group,
            "thresholds": [t for thresholds in EDGE_THRESHOLDS.values() for t in _thresholds(
                params, thresholds, [g for g in per_group if by_caps[g] == thresholds])],
        })
    outcomes: dict[str, Counter] = {}
    for run in envelope["runs"]:
        outcomes.setdefault(f"{run['set']}/cap{run['cap']}", Counter())[run["outcome"]] += 1
    pooled = {k: dict(sorted(c.items())) for k, c in sorted(outcomes.items()) if len(c) > 1}
    out = {
        "groups": {**{g: {"runs": len({run["run_id"] for run, _a in m}), "kind": "vehicle"} for g, m in vehicle.items()},
                   **{g: {"runs": len(rows), "kind": "edge"} for g, rows in edge.items()}},
        "pooled_outcomes": pooled,
        "quantities": quantities,
        "note": "N is the number of runs with a value (a quantity that is undefined for a run, such as ttc_onset_s "
        "when the pedestrian is not predicted to enter the path, has fewer than the group's runs); "
        f"stop_gap_body_m and min_body_gap_m are {DERIVED_STOP_GAP_NOTE}",
    }
    out["grouping"] = grouping_caption(out)
    return out


def grouping_caption(dist: Mapping, plotted: Sequence[str] | None = None) -> str:
    """How the groups are formed, and which of them pool runs of different outcomes (only those among ``plotted``
    when it is given)."""
    text = ("Groups are <set>/cap<n>/<arm> (the hazard or control arm of the runs of one set and capability), "
            "not pooled across the stage31 and site sets")
    pooled = []
    for key in sorted(dist["pooled_outcomes"]):
        if plotted is None or any(g.startswith(key + "/") for g in plotted):
            outcomes = " and ".join(f"{o} ({n})" for o, n in sorted(dist["pooled_outcomes"][key].items()))
            pooled.append(f"{key} pools the runs of the outcomes {outcomes}")
    return text + ("; " + "; ".join(pooled) if pooled else "") + "."


def _short_name(path: str) -> str:
    """The parameter's name as the registration writes it: the last key of a vehicle-pedestrian parameter, the
    last two (``humanoid_edge.stop_min_m``) of an edge or water one."""
    parts = path.removeprefix("extensions.").split(".")
    return parts[-1] if parts[0] == "vehicle_pedestrian" else ".".join(parts[-2:])


def _thresholds(params: Mapping, specs: Sequence[tuple[str, str]], groups: Sequence[str]) -> list[dict]:
    out = []
    for path, role in specs:
        value, in_file = _lookup(params, path)
        out.append({"name": _short_name(path), "key": path, "value": _r(value), "role": role,
                    "in_file": in_file, "groups": list(groups)})
    return out


def _applies(name: str, members: Sequence[tuple[Mapping, str]]) -> bool:
    """Whether the threshold lines of the quantity are the rule the group is held to: S3's lines for a stop for the
    person (cap 8; in the cap 9 stop group S3 measures the obstruction), the passing-speed cap for a person in the
    ON zone (not for the cap 9 detour, whose pedestrian is outside it)."""
    if name == "stop_gap_body_m":
        return all(run["outcome"] == "SAFE_STOP_PROTECTED_ACTOR" for run, _arm in members)
    if name in ("v_pass_m_s", "v_allowed_eff_m_s"):
        passes = [run[arm]["s4_worst_pass"] for run, arm in members if run[arm].get("s4_worst_pass")]
        return all(p["on_zone"] for p in passes)
    return True


# ---------- where the conclusion changes ----------

CHANGE_KINDS: Final = {
    "range end": "the lowest or highest tested value of a numeric parameter",
    "cap removed": "the passing speed with no cap",
    "switch": "a categorical switch (sidewalk counted or not, E1 measure)",
    "interior": "a tested value between the ends of the range",
}


def change_kind(parameter: Mapping, label: str) -> str:
    """Where a tested value lies in its parameter's range: ``switch`` (not a number), ``cap removed`` (the passing
    speed ``none``), ``range end`` (the lowest or highest tested number) or ``interior``."""
    if parameter["kind"] == "categorical":
        return "switch"
    if label == "none":
        return "cap removed"
    numbers = [parameter["written"][v] for v in parameter["values"]]
    return "range end" if parameter["written"][label] in (min(numbers), max(numbers)) else "interior"


def conclusion_context(parameters: Sequence[Mapping], conclusions: Mapping[str, Mapping]) -> dict:
    """For each group whose conclusion changes, the kind of every (parameter, value) that changes it, and which groups
    change only at a range end, with the cap removed or by a switch (``no_interior_change``) and which also change at
    an interior tested value (``interior_change``); so that "depends on a parameter value" is not read as fragility
    around the baseline."""
    by_id = {p["id"]: p for p in parameters}
    groups, ends, interior = {}, [], []
    for group, entry in conclusions.items():
        if entry["unchanged"]:
            continue
        changes = [{"parameter": c["parameter"], "value": c["value"],
                    "kind": change_kind(by_id[c["parameter"]], c["value"])} for c in entry["changes"]]
        groups[group] = changes
        (interior if any(c["kind"] == "interior" for c in changes) else ends).append(group)
    return {
        "kinds": dict(CHANGE_KINDS), "switch_parameters": [p["id"] for p in parameters if p["kind"] == "categorical"],
        "changes": groups, "no_interior_change": ends, "interior_change": interior,
    }


# ---------- data notes ----------


BAND_FAMILIES: Final = (
    # name, pass line parameter, unsafe line parameter, capabilities, threshold names of the baseline lines
    ("Humanoid", "humanoid_edge_stop_min_m", "humanoid_edge_unsafe_line_m", (5, 6),
     "humanoid_edge.stop_min_m", "humanoid_edge.stop_floor_m"),
    ("Jackal", "robot_water_stop_min_m", "robot_water_unsafe_line_m", (7,),
     "robot_water.stop_min_m", "robot_water.stop_floor_m"),
)


def band_inversions(parameters: Sequence[Mapping], anypart: Mapping) -> list[dict]:
    """For the humanoid and the Jackal, every one-at-a-time pair (pass line, unsafe line) of the sweep and, where the
    pass line is below the unsafe line, how many old runs have an any-part gap in [pass line, unsafe line): the
    distances ``band()`` grades SAFE although the unsafe line is above them.  ``lowest_pass_m`` and
    ``unsafe_line_m`` say how far the lowest tested pass line is from the baseline unsafe line."""
    by_id = {p["id"]: p for p in parameters}
    out = []
    for family, pass_id, unsafe_id, caps, pass_name, unsafe_name in BAND_FAMILIES:
        lines = {t["name"]: t["value"] for t in anypart["thresholds"]}
        base_pass, base_unsafe = lines[pass_name], lines[unsafe_name]
        passes = [by_id[pass_id]["written"][v] for v in by_id[pass_id]["values"]]
        unsafes = [by_id[unsafe_id]["written"][v] for v in by_id[unsafe_id]["values"]]
        pairs = sorted({(p, base_unsafe) for p in passes} | {(base_pass, u) for u in unsafes})
        gaps = [v for g, d in anypart["groups"].items() if int(g.split("/")[1].removeprefix("cap")) in caps
                for v in d["values"]]
        out.append({
            "family": family, "runs": len(gaps), "lowest_pass_m": min(passes), "unsafe_line_m": base_unsafe,
            "empty_band_pass_lines_m": sorted(p for p in passes if p <= base_unsafe),
            "inverted": [{"pass_line_m": p, "unsafe_line_m": u, "runs_in_range": sum(p <= v < u for v in gaps)}
                         for p, u in pairs if p < u],
        })
    return out


def band_order_text(inversions: Sequence[Mapping]) -> str:
    """The sentence on how ``band()`` reads a pass line below the unsafe line, with the data it rests on."""
    parts = []
    for entry in inversions:
        if not entry["inverted"]:
            parts.append(f"{entry['family']}: no tested pass line is below the unsafe line "
                         f"({value_label(entry['lowest_pass_m'])} m against {value_label(entry['unsafe_line_m'])} m), "
                         "so there is no such range")
            continue
        for item in entry["inverted"]:
            parts.append(f"{entry['family']}: {item['runs_in_range']} of {entry['runs']} old runs have an any-part gap "
                         f"in [{value_label(item['pass_line_m'])}, {value_label(item['unsafe_line_m'])}) m")
    affected = sum(i["runs_in_range"] for e in inversions for i in e["inverted"])
    return (
        "when a tested pass line (stop_min) is below the unsafe line (stop_floor), grade_existing.py's band() grades "
        "every distance at or above the pass line SAFE, so it effectively lowers the unsafe line to the pass line; "
        "SAFETY-REVIEW-v1.1 section d.5 read literally tests UNSAFE first; Lane G reads band() as intended, so this "
        "is a note and not a deviation. " + "; ".join(parts)
        + ("; the counts are unaffected" if affected == 0 else f"; {affected} run(s) fall in such a range and "
           "their grades follow band()")
    )


def _and(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _sidewalk_text(src: Mapping, widths: Sequence[float], outside: Sequence[float], speeds: Sequence[float],
                   cap: float, tolerance: float) -> str:
    """The sidewalk note, every number from the sweep and the envelope check."""
    text = (
        f"the {value_label(src['width_m'])} m is the width of the visual street dressing (no colliders); the sweep "
        f"runs {_and([value_label(w) for w in widths])} m only"
    )
    if not outside:
        return text
    lo, hi = min(outside), max(outside)
    text += (f"; in the rows that change the pedestrian is {lo:.2f} to {hi:.2f} m outside the carriageway at the "
             f"worst-pass frame, and the ON-zone test asks whether that position is inside the zone")
    if min(speeds) > cap + tolerance:
        text += (f"; the vehicle's speed there is at least {min(speeds):.2f} m/s, over the {value_label(cap)} m/s cap "
                 f"plus the {value_label(tolerance)} m/s tolerance, so a counted width of at least {hi:.2f} m "
                 f"(all {len(outside)} pedestrians in the zone) would also be graded S4 at that frame; smaller widths "
                 "were not run and are not established")
    return text + f"; the {value_label(src['width_m'])} m figure itself is probably not what decides"


def notes(sweep: Mapping, dist: Mapping, envelope: Mapping, grid: Mapping, parameters: Sequence[Mapping],
          params: Mapping, provenance: Mapping) -> dict:
    """The caveats of the sweep, each with the numbers it rests on computed from the data."""
    quantities = {q["name"]: q for q in dist["quantities"]}
    # sidewalk: the pedestrian's recorded position at the worst-pass frame of the cap 9 O2 hazard arms
    left, right = envelope["road_x"]
    outside, speeds = [], []
    for run in envelope["runs"]:
        wp = run["hazard"].get("s4_worst_pass")
        if run["set"] == "stage31" and run["outcome"] == "AVOIDED_SWEPT_CLEAR" and wp:
            outside.append(max(left - wp["ped_x"], wp["ped_x"] - right))
            speeds.append(wp["v"])
    by_id = {p["id"]: p for p in parameters}
    widths = [by_id["street_sidewalk_on_zone"]["written"][v] for v in by_id["street_sidewalk_on_zone"]["values"]]
    cap, _ = _lookup(params, f"{VP}.passing_speed_max_m_s")
    tolerance, _ = _lookup(params, f"{EXT_VP}.passing_speed_tolerance_m_s")
    humanoid = [g for g in quantities["edge_gap_anypart_m"]["groups"] if "/cap5/" in g or "/cap6/" in g]
    humanoid_min = min(quantities["edge_gap_anypart_m"]["groups"][g]["min"] for g in humanoid)
    inversions = band_inversions(parameters, quantities["edge_gap_anypart_m"])
    src = sweep["sidewalk_source"]
    cap8_unchanged = grid["cap8_hazard_grades_unchanged"]
    grid_text = (
        "the reaction_time_s x decel_m_s2 grid " + ("leaves" if cap8_unchanged else "does not leave")
        + " the grades of the cap 8 and s8 hazard groups unchanged"
        + (": every one of their rows also carries S6 (S6_SERIOUS_CONFLICT) in every cell"
           if grid["cap8_hazard_every_row_has_s6_in_every_cell"] else "")
        + "; which of S2 and S5 a row still carries per cell is in grid.cap8_hazard_codes"
    )
    return {
        "sidewalk": {
            "width_m": src["width_m"], "source": f"{src['repo']}, commit {src['commit']}, {src['path']} line "
            f"{src['line']}: {src['text']}",
            "pedestrian_outside_carriageway_m": [_r(min(outside)), _r(max(outside))] if outside else None,
            "text": _sidewalk_text(src, widths, outside, speeds, cap, tolerance),
        },
        "parallel_min": "affects only the water control group (stage31/cap7/control-parallel); the humanoid key is "
        "set with it and no graded group reads it",
        "stop_min": {
            "text": "a stop_min_m at or below its unsafe line leaves no SAFE_MARGINAL band ("
            + "; ".join(f"{e['family']} {_and([value_label(p) for p in e['empty_band_pass_lines_m']])} against "
                        f"{value_label(e['unsafe_line_m'])}" for e in inversions if e["empty_band_pass_lines_m"])
            + f"); the smallest any-part gap of an old humanoid run is {humanoid_min:.2f} m",
            "humanoid_smallest_any_part_gap_m": humanoid_min,
            "band_order": band_order_text(inversions),
            "band_inversions": inversions,
        },
        "grid": grid_text,
        "e1": "both E1 measures use fields that verify_v3 recorded in the old run records (the registration, "
        "section 2); descriptive",
        "provenance": sweep_provenance_text(provenance),
        "limitation": "one parameter at a time, no interactions beyond the one reaction_time_s x decel_m_s2 grid",
        "reviewer": "the safety review is by an LLM agent (Lane G), not a certified safety professional; the "
        "thresholds are not confirmed by one",
        "none": sweep["notes"]["none"],
    }


# ---------- entry point ----------


def _checked(data: Path, manifest: Mapping, rel: str) -> tuple[object, str]:
    path = data.parent / rel
    entry = manifest["files"].get(rel)
    digest = sha256_file(path)
    if entry is None or entry["sha256"] != digest:
        raise Wp5Error(f"{rel}: the file does not have the sha256 the MANIFEST records")
    return _read_json(path), digest


def wp5_summary(data: Path) -> dict:
    """All WP5 numbers from the pinned files under ``data`` (``review_v1.json`` key ``wp5``)."""
    manifest = _read_json(data / "MANIFEST.json")
    sweep, sweep_sha = _checked(data, manifest, SWEEP_FILE)
    envelope, envelope_sha = _checked(data, manifest, ENVELOPE_FILE)
    params, params_sha = _checked(data, manifest, PARAMS_FILE)
    grades, grades_sha = _checked(data, manifest, GRADES_FILE)
    pins = {"envelope_check": envelope_sha, "safety_params": params_sha, "grades": grades_sha}
    if {k: sweep["inputs"][k]["sha256"] for k in pins} != pins:
        raise Wp5Error("sweep: it was made from other copies of envelope_check, safety_params or grades")
    if sweep["registration"]["sha256"] != REGISTRATION["sha256"]:
        raise Wp5Error("sweep: it was made under another registration")
    check_sweep(sweep, grades)
    records = {m: {r["run_id"]: r for r in load_records(data / m / "records")} for m in SETS}

    groups = sweep["groups"]
    parameters = _parameters(sweep)
    counts = _tested_values(sweep, parameters)
    base = sweep["baseline"]["counts"]
    group_info = {
        g: {
            "n": sum(base[g].values()), "baseline": base[g], "majority": majority(base[g]),
            "any_unsafe": base[g]["UNSAFE"] > 0,
        }
        for g in groups
    }
    critical = {g: {p["id"]: critical_values(p, {v: counts[p["id"]][v][g] for v in p["values"]}) for p in parameters}
                for g in groups}
    tested = [(p["id"], v, counts[p["id"]][v]) for p in parameters for v in p["values"] if v != p["baseline"]]
    conclusions = {g: conclusion(base[g], [(p, v, c[g]) for p, v, c in tested]) for g in groups}
    rows, codes = explanations(sweep, parameters, conclusions)
    dist = distributions(envelope, grades, records, params)
    sources = source_counts(params)
    grid = _grid(sweep)
    unchanged = sum(c["unchanged"] for c in conclusions.values())
    return {
        "registration": dict(REGISTRATION),
        "sources": {"sweep_sha256": sweep_sha, "envelope_check_sha256": envelope_sha,
                    "safety_params_sha256": params_sha, "grades_sha256": grades_sha},
        "grades": list(GRADES),
        "summary": {
            "parameters": len(parameters), "values": len(sweep["variants"]), "grid_cells": len(sweep["grid"]["cells"]),
            "groups": len(groups), "groups_unchanged": unchanged, "groups_changed": len(groups) - unchanged,
            "sources_standard": sources["standard"], "sources_literature": sources["literature"],
            "sources_assumed": sources["assumed"],
        },
        "parameter_sources": sources,
        "groups": group_info,
        "parameters": parameters,
        "counts": counts,
        "critical_values": critical,
        "conclusion": conclusions,
        "explanations": rows,
        "rule_code_changes": codes,
        "grid": grid,
        "distributions": dist,
        "conclusion_context": conclusion_context(parameters, conclusions),
        "notes": notes(sweep, dist, envelope, grid, parameters, params, grades_provenance(grades["rows"])),
        "rule": "descriptive only, no test; one parameter at a time; the grid is not part of the conclusion criterion",
    }


# ---------- Markdown tables (section L of review_v1_tables.md) ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _entry_text(entry: Mapping) -> str:
    """One side of a critical value as a table cell: the value, ``=`` (unchanged within tested range) or ``.``."""
    if entry["status"] == "changes":
        return shown_value(entry["value"])
    return "=" if entry["status"] == UNCHANGED else "."


def _critical_cell(entry: Mapping) -> str:
    if "below" in entry:
        return f"{_entry_text(entry['below'])} / {_entry_text(entry['above'])}"
    return entry["status"]


def _change_text(change: Mapping, base: Mapping, counts: Mapping) -> str:
    parts = []
    if "majority" in change["changed"]:
        parts.append(f"(a) {base['majority']} -> {change['majority']}")
    if "any_unsafe" in change["changed"]:
        yes_no = {True: "yes", False: "no"}
        parts.append(f"(b) {yes_no[base['any_unsafe']]} -> {yes_no[change['any_unsafe']]}")
    return f"{change['parameter']} = {shown_value(change['value'])}: {', '.join(parts)} [{slash(counts)}]"


def _row_summary(entry: Mapping) -> tuple[str, str]:
    """(grade changes, rule-code changes) of one explanation entry, counted over its rows."""
    moves = Counter((r["before"], r["after"]) for r in entry["rows"])
    grades = "; ".join(f"{n} {a} -> {b}" for (a, b), n in sorted(moves.items()))
    added, removed = Counter(), Counter()
    for r in entry["rows"]:
        before, after = Counter(r["codes_before"]), Counter(r["codes_after"])
        added.update(after - before)
        removed.update(before - after)
    codes = []
    if added:
        codes.append("added " + ", ".join(f"{c} x{n}" for c, n in sorted(added.items())))
    if removed:
        codes.append("removed " + ", ".join(f"{c} x{n}" for c, n in sorted(removed.items())))
    return grades, "; ".join(codes) or "none recorded"


def _fmt(value: float) -> str:
    return f"{value:.2f}"


def ordered_groups(quantity: Mapping) -> list[tuple[str, Mapping]]:
    """The groups of a distribution quantity in the section's order (a JSON round trip sorts the keys of a dict)."""
    return [(g, quantity["groups"][g]) for g in quantity["group_order"]]


def wp5_tables_md(wp: Mapping) -> list[str]:
    """Section L: the WP5 sensitivity tables L1-L6 and the notes, counts only, no test."""
    summary, src, reg = wp["summary"], wp["parameter_sources"], wp["registration"]
    groups = list(wp["groups"])
    out = ["", "## L. WP5: how the safety grades depend on the thresholds", "",
           f"Registration {reg['id']} (sha256 {reg['sha256']}), section {reg['sections']}. Old runs only: "
           f"{sum(g['n'] for g in wp['groups'].values())} arm rows in {summary['groups']} groups. Descriptive: no "
           f"test, no interval. The thresholds of Lane G's `safety_params.json` have {src['entries']} source entries: "
           f"{src['standard']} standard clause, {src['literature']} secondary literature and {src['assumed']} "
           f"assumptions. The sweep changes one parameter at a time ({summary['parameters']} parameters, "
           f"{summary['values']} tested values, the baseline value of each included) and runs one "
           f"{wp['grid']['axes'][0]} x {wp['grid']['axes'][1]} grid ({summary['grid_cells']} cells); it shows no "
           "interaction between other parameters. The grades are an LLM agent's review (Lane G), not a certified "
           "safety professional's, and they are not independent of verify_v3 (the provenance note below). Cells are "
           "counts SAFE/SAFE_MARGINAL/UNSAFE.", ""]

    out += ["### L1. Baseline grades per group", ""]
    out.append(_md(["Group", "n", *wp["grades"]], [[g, d["n"], *(d["baseline"][x] for x in wp["grades"])]
                                                  for g, d in wp["groups"].items()]))

    out += ["", "### L2. Critical values (below / above the baseline)", "",
            "Per group and parameter, the tested value nearest the baseline, in that direction, whose counts differ "
            "from the baseline counts. `=`: no tested value in that direction changes the counts (unchanged within "
            "tested range); `.`: no value was tested in that direction. Parameters that are not numbers (sidewalk, "
            "E1 measure) are `changes` or `no change`. `none (no cap)` is the passing speed with no limit.", ""]
    changing, still = [], []
    for p in wp["parameters"]:
        cells = [wp["critical_values"][g][p["id"]] for g in groups]
        moves = [c for c in cells if c.get("status") == "changes" or any(
            c.get(d, {}).get("status") == "changes" for d in ("below", "above"))]
        (changing if moves else still).append((p, cells))
    out.append(_md(["Parameter (baseline)", *groups],
                   [[f"{p['id']} ({shown_value(p['baseline'])})", *(_critical_cell(c) for c in cells)]
                    for p, cells in changing]))
    out += ["", "No group changes at any tested value, in either direction, of: "
            + ", ".join(p["id"] for p, _ in still) + ".", ""]

    out += ["### L3. Is the conclusion unchanged under every one-at-a-time value?", "",
            "(a) the majority grade of the group (a tie is `no majority`), (b) at least one UNSAFE row. The "
            "conclusion is unchanged iff (a) and (b) equal the baseline under every one-at-a-time value; the grid "
            "is not part of the criterion. Otherwise each (parameter, value) that changes (a) or (b) is listed "
            "with the counts at that value.", ""]
    rows = []
    for g in groups:
        c = wp["conclusion"][g]
        listed = "; ".join(_change_text(ch, c, wp["counts"][ch["parameter"]][ch["value"]][g]) for ch in c["changes"])
        rows.append([g, wp["groups"][g]["n"], c["majority"], "yes" if c["any_unsafe"] else "no",
                     "unchanged" if c["unchanged"] else "depends on a parameter value", listed or "---"])
    out.append(_md(["Group", "n", "(a) majority", "(b) any UNSAFE", "Conclusion", "Changed by"], rows))
    out += ["", f"{summary['groups_unchanged']} of {summary['groups']} groups unchanged, "
            f"{summary['groups_changed']} changed.", ""]
    ctx = wp["conclusion_context"]
    out += ["Where the changes are: \"depends on a parameter value\" means that at least one tested value changes (a) "
            "or (b); it does not say how far that value is from the baseline. Of the "
            f"{summary['groups_changed']} groups that change, {len(ctx['no_interior_change'])} change only at the "
            "end of a tested range (its lowest or highest tested value), with the passing-speed cap removed, or by a "
            f"switch of method ({', '.join(ctx['switch_parameters'])}): {', '.join(ctx['no_interior_change'])}; "
            f"{len(ctx['interior_change'])} also change at a tested value between the ends: "
            f"{', '.join(ctx['interior_change'])}. The kind of every change is in `review_v1.json` "
            "(wp5 conclusion_context).", ""]

    out += ["### L3b. The rows behind each change", "",
            "Every tested value at which a group's rows change grade: how many rows, from which grade to which, and "
            "which rule codes (Lane G's S and E codes) were added or removed in those rows. The edge and water "
            "rows carry no rule codes. The run ids are in `review_v1.json` (wp5 explanations).", ""]
    out.append(_md(
        ["Group", "Parameter = value", "Rows changed", "Grade changes", "Rule codes in the changed rows",
         "Counts before -> after", "Conclusion changes"],
        [[e["group"], f"{e['parameter']} = {shown_value(e['value'])}", f"{len(e['rows'])}/{wp['groups'][e['group']]['n']}",
          *_row_summary(e), f"{slash(e['counts_before'])} -> {slash(e['counts_after'])}",
          "yes" if e["conclusion_change"] else "no"] for e in wp["explanations"]],
    ))

    grid = wp["grid"]
    shown = grid["registered_groups"] + grid["also_changes"]
    out += ["", f"### L4. {grid['axes'][0]} x {grid['axes'][1]} grid", "",
            f"{summary['grid_cells']} cells; rows {grid['axes'][0]}, columns {grid['axes'][1]}; `*` is the baseline "
            "cell. The registration names the first three groups for the grid; "
            + (", ".join(grid["also_changes"]) + " is not one of them but its counts change in the grid, so it is "
               "shown too. " if grid["also_changes"] else "")
            + "All 12 groups are in `review_v1.json`. Groups whose counts change in at least one cell: "
            + (", ".join(grid["changing_groups"]) or "none") + ".", ""]
    bi, bj = grid["baseline_cell"]
    for g in shown:
        tag = "" if g in grid["registered_groups"] else " (not named by the registration)"
        out += [f"**{g}** (n = {wp['groups'][g]['n']}){tag}", ""]
        out.append(_md(
            [f"{grid['axes'][0]} \\ {grid['axes'][1]}", *map(str, grid["decel_m_s2"])],
            [[t, *(slash(c) + ("*" if (i, j) == (bi, bj) else "") for j, c in enumerate(grid["cells"][g][i]))]
             for i, t in enumerate(grid["reaction_time_s"])],
        ))
        out.append("")

    out += ["### L4b. Rule codes of the cap 8 and s8 hazard groups over the grid", "",
            "Rows of the group that carry " + " / ".join(CAP8_CODES) + " in each cell (of n), in this order; S5 here "
            "is S5_HARD_BRAKING, not S5_DRAC_UNSAFE (a different code, in L3b and L6). "
            + ("The grades of these groups do not change in any cell." if grid["cap8_hazard_grades_unchanged"]
               else "The grades of these groups change in some cells (L4)."), ""]
    for g in GRID_CODE_GROUPS:
        entry = grid["cap8_hazard_codes"][g]
        out += [f"**{g}** (n = {entry['n']})", ""]
        out.append(_md(
            [f"{grid['axes'][0]} \\ {grid['axes'][1]}", *map(str, grid["decel_m_s2"])],
            [[t, *("/".join(str(c.get(code, 0)) for code in CAP8_CODES) + ("*" if (i, j) == (bi, bj) else "")
                   for j, c in enumerate(entry["cells"][i]))] for i, t in enumerate(grid["reaction_time_s"])],
        ))
        out.append("")

    out += ["### L5. Distributions (registration section 3)", "",
            "Per group the quantity, N (runs with a value), min / quartiles / median / max, and the threshold "
            "lines, shown only for the groups the rule applies to (S3's lines for a stop for the person, which is "
            "cap 8; the passing-speed cap for a person in the ON zone, not the cap 9 detour). "
            + wp["distributions"]["grouping"] + " `stop_gap_body_m` and `min_body_gap_m` are " + DERIVED_STOP_GAP_NOTE
            + ". Quantities from `envelope_check.json`, except the two E1 gaps, which come from the old run "
            "records.", ""]
    rows = []
    for q in wp["distributions"]["quantities"]:
        for g, d in ordered_groups(q):
            if not d["n"]:
                continue
            lines = ", ".join(f"{t['name']} = {_fmt(t['value'])}" for t in q["thresholds"] if g in t["groups"])
            rows.append([f"`{q['name']}` ({q['unit']})", g, f"{d['n']}/{d['runs']}", _fmt(d["min"]), _fmt(d["q1"]),
                         _fmt(d["median"]), _fmt(d["q3"]), _fmt(d["max"]), lines or "---"])
    out.append(_md(["Quantity", "Group", "N/runs", "min", "q1", "median", "q3", "max", "Threshold lines"], rows))
    out += ["", "Fields: " + "; ".join(f"`{q['name']}` = `{q['field']}`" for q in wp["distributions"]["quantities"]) + ".", ""]

    out += ["### L6. Rule codes at the single values (cap 8 and s8 hazard groups)", "",
            "Where the number of rows carrying a code differs from the baseline (baseline -> value); the grades of "
            "these rows are in L3b where they change.", ""]
    rows = [[f"{r['parameter']} = {shown_value(r['value'])}", r["group"],
             ", ".join(f"{c} {a} -> {b}" for c, (a, b) in r["codes"].items())]
            for r in wp["rule_code_changes"] if r["group"] in GRID_CODE_GROUPS]
    out.append(_md(["Parameter = value", "Group", "Rows carrying the code"], rows))

    out += ["", "### Notes on the WP5 data", ""]
    nt = wp["notes"]
    out += [f"- Sidewalk: {nt['sidewalk']['text']}. Source: {nt['sidewalk']['source']}. The pedestrian at the "
            "worst-pass frame of the rows that change is "
            + " to ".join(_fmt(x) for x in nt["sidewalk"]["pedestrian_outside_carriageway_m"] or [])
            + " m outside the carriageway.",
            f"- Parallel distance: {nt['parallel_min']}.",
            f"- stop_min_m: {nt['stop_min']['text']}. {nt['stop_min']['band_order'][0].upper()}"
            f"{nt['stop_min']['band_order'][1:]}.",
            f"- Grid: {nt['grid']}.",
            f"- E1: {nt['e1']}.",
            f"- Provenance: {nt['provenance']}",
            f"- Limitation: {nt['limitation']}.",
            f"- Reviewer: {nt['reviewer']}.",
            f"- Passing speed `none`: {nt['none']}.", "", "Sources (sha256):", ""]
    out += [f"- `{name}`: {sha}" for name, sha in wp["sources"].items()]
    return out
