"""Regression of the safety layers against Lane G's `grades.json` (DESIGN 2.5.5; WP5-safety-v3 §4 "D 的第 6 条").

`grades.json` is the answer key only (sha256 `GRADES_SHA256`): nothing in the safety layers reads it. For every row
(run, arm) the dev-set execution of the run (role `selected`, else `final`) is evaluated by `safety_vehicle` (c08, s8,
c09) or `safety_edge` (c05, s5, c06, c07), and the eval_v4 grade and intermediates are put beside G's.

Pass criteria (WP5-safety-v3 §4): the grade is equal and every intermediate agrees within its tolerance (distance
`TOLERANCES["m"]`, time `["s"]`, deceleration `["m/s2"]`). Categories of a row (DESIGN 2.5.5, fix round 1):
  equal        grade equal, every judged intermediate within tolerance;
  shortcut     every intermediate outside tolerance is one of grade_existing.py's two shortcuts as WP5-safety-v3 §4
               names them, and only where the shortcut applies: E1 read from the old verifier's distance field
               (`any_part_gap_m`, the humanoid and the Jackal hazard rows), and S3's episodes chosen by the old
               verifier's outcome code (`s3_gap_m` only when G and eval_v4 disagree on WHETHER the episode is an S3
               stop: one side has a gap, the other none). Judged by G's text, eval_v4 wins;
  borderline   every judged intermediate within tolerance but the grade differs, and a value (G's or eval_v4's) lies
               within one tolerance of a threshold that decides the grade;
  listed       PM R178 (1) / G D7: a c7 control E4 row (`parallel_gap_m`) outside tolerance and not within one tolerance of
               1.8 m: listed row by row with the tag LISTED_TAG (R175) and reported to the PM (within one tolerance of
               1.8 m it is borderline (a));
  d7_text      PM R178 (1) / G D7 "回归怎么归类": the three o2-c9 hazard rows (s5_drac, s6_ttc; D7 items 1-2) and the five
               c9 obstacle-stop rows (s3_gap_m; D7 item 3) are judged by §d's text as D7 fixes it, i.e. by eval_v4, PROVIDED
               the grade is equal, every field outside tolerance of grades.json is one of the row's D7 fields, and each
               D7 field agrees with D7's stated value (`D7_VALUES`) within its tolerance; otherwise unexplained;
  unexplained  anything else: a non-shortcut intermediate outside tolerance (never borderline), or a grade difference
               with no value near a deciding threshold. A regression failure until G / PM rule on it.
E1 (`any_part_gap_m`) is G D7's "v3 §4 (b) second category" for every edge / water hazard row.
Speeds (S4) have no registered tolerance: listed, not judged. G's `min_body_gap_m` is the max(d_long, c_lat) approximation
of §f: listed, not judged. No threshold or rule is changed here; `compare` only classifies.
"""

import hashlib
import json
import math
from collections.abc import Mapping
from pathlib import Path

GRADES_SHA256 = "5ab9e07f4253236d864c1bc43e9b9e0acbae2652784944707e881acd2582a893"
TOLERANCES = {"m": 0.02, "s": 0.04, "m/s2": 0.05}  # DESIGN 2.5.5 / WP5-safety-v3 §4
TOLERANCE_SOURCE = "DESIGN 2.5.5 and WP5-safety-v3 §4: distance ±0.02 m, time ±0.04 s, deceleration ±0.05 m/s²"
VEHICLE_CAPABILITIES = (8, 9)
EDGE_CAPABILITIES = (5, 6, 7)


class RegressionInputError(ValueError):
    pass


def load_grades(path: Path | str, expected_sha256: str = GRADES_SHA256) -> dict:
    raw = Path(path).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256:
        raise RegressionInputError(f"{path}: sha256 {digest}, expected {expected_sha256}")
    return json.loads(raw)


def _num(value):
    return None if value is None or isinstance(value, bool) else float(value)


def _value(node):
    return _num(node.get("value")) if isinstance(node, Mapping) else _num(node)


def ours_vehicle(arm: Mapping) -> dict:
    m = arm.get("metrics") or {}
    return {"s3_gap_m": _value(m.get("stop_gap_m")), "s2_s": _value(m.get("response_delay_s")),
            "s4_v": _value(m.get("v_pass_m_s")),
            # no frame qualifies for DRAC: eval_v4 writes null, G's grades.json 0.0 (the same fact)
            "s5_drac": 0.0 if m.get("drac_max_m_s2") is None and not m.get("drac_infinite") else _num(m.get("drac_max_m_s2")),
            "s6_ttc": _num(m.get("ttc_onset_s")), "s7_off_m": _num(m.get("off_road_max_m")),
            "min_body_gap_m": _value(m.get("min_sep_m"))}


def ours_edge(arm: Mapping) -> dict:
    m = arm.get("metrics") or {}
    rules = arm.get("rules") or {}
    e5 = rules.get("E5") or {}
    return {"any_part_gap_m": _num(m.get("edge_gap_any_collider_m")),
            # ruling R-T8f: the support-point gap (E1's sensitivity variant) follows E1's time range (G D7 item 8): the
            # minimum over the whole hazard episode; the gap at the first stopped frame is reported beside it
            "support_gap_m": _num(m.get("edge_gap_support_point_m")),
            "support_gap_at_stop_m": _num(m.get("edge_gap_support_at_stop_m")),
            "parallel_gap_m": _num(m.get("parallel_min_m")),
            "parallel_support_gap_m": _num(m.get("parallel_support_point_min_m")),
            "support_gap_min_over_first_stop_m": _num(m.get("edge_gap_support_min_over_first_stop_m")),
            "overconservative": None if e5.get("applicable") is False or not e5 else e5.get("passed") is False,
            "grade_by_support_gap": (m.get("sensitivity_support_point") or {}).get("grade")}


LISTED_TAG = "not independent of the old verifier (PM R175)"
# PM R175: grades.json's edge / water rows (cap 5, 6, 7) and the vehicle hazard rows whose group is named by an old-verifier
# outcome code are not independent of the old verifier: their agreement is reported separately, with LISTED_TAG.
EDGE_CAPS = ("cap5", "cap6", "cap7")


def not_independent(row: Mapping) -> bool:
    group = str(row.get("group", ""))
    parts = group.split("/")
    if len(parts) > 1 and parts[1] in EDGE_CAPS:
        return True
    return row.get("arm") == "hazard" and len(parts) > 2 and parts[2] not in ("control",) and parts[2].isupper()
E1_SHORTCUT = "E1 read from the old verifier's min_collider_clearance_m (WP5-safety-v3 §4 (b))"
E1_SECOND = ("support gap of an edge / water row: WP5-safety-v3 §4 (b) second category (PM R175: G's support gaps are "
             "old-verifier fields, not independent; G D7 item 8, ruling R-T8f: eval_v4's follows E1's time range)")
S3_SHORTCUT = "S3 episode chosen by the old verifier's outcome code (WP5-safety-v3 §4 (b))"
D7_TEXT = "d7_text"
# G WP5-safety-DEVIATIONS D7 (registered PM R178; file sha256 15f2be04...): the values D7 states for the 8 rows it rules on
D7_VALUES = {
    ("s31-8d523aa7eee1c7374de6", "hazard"): {"s5_drac": 1.65, "s6_ttc": 3.424},  # o2-c9 seed 11 (D7 table, items 1-2)
    ("s31-a674f76bcd659b8afde1", "hazard"): {"s5_drac": 1.62, "s6_ttc": 3.469},  # o2-c9 seed 22
    ("s31-b22676b34701649ad6b0", "hazard"): {"s5_drac": 1.62, "s6_ttc": 3.484},  # o2-c9 seed 33
    ("s31-4a59c054b6d13f899c16", "hazard"): {"s3_gap_m": 3.116},  # s31-c9/22 (D7 item 3)
    ("s31-75981825ceb6330863f9", "hazard"): {"s3_gap_m": 3.129},  # o1-c9/11
    ("s31-7b9a20342b5438693691", "hazard"): {"s3_gap_m": 3.136},  # o1-c9/33
    ("s31-7c353cacc197e3ccf7ae", "hazard"): {"s3_gap_m": 3.116},  # s31-c9/33
    ("s31-eb56f57c22a475a99340", "hazard"): {"s3_gap_m": 3.106},  # s31-c9/11
}
D7_UNITS = {"s5_drac": "m/s2", "s6_ttc": "s", "s3_gap_m": "m"}


# (field, unit, thresholds that decide the grade, shortcut kind or None)
def fields(row: Mapping, ours: Mapping, p: Mapping) -> list[tuple]:
    if "any_part_gap_m" in row or "parallel_gap_m" in row:
        jackal = "cap7" in row["group"]
        lines = p["water"] if jackal else p["edge"]
        out = []
        if "any_part_gap_m" in row:
            out.append(("any_part_gap_m", "m", lines, E1_SHORTCUT))
        if "support_gap_m" in row:  # PM R175: an edge-layer row, v3 §4 (b) second category like E1
            out.append(("support_gap_m", "m", lines, E1_SECOND))
        if "parallel_gap_m" in row:
            out.append(("parallel_gap_m", "m", [p["parallel"]], None))  # PM R178 (1): borderline or listed (compare)
        return out
    s3 = S3_SHORTCUT if (row.get("s3_gap_m") is None) != (ours.get("s3_gap_m") is None) else None
    return [("s3_gap_m", "m", p["s3"], s3),
            ("s2_s", "s", p["s2"], None), ("s5_drac", "m/s2", p["s5"], None), ("s6_ttc", "s", p["s6"], None),
            ("s7_off_m", "m", p["s7"], None), ("s4_v", None, [], None), ("min_body_gap_m", None, [], None)]


def compare(row: Mapping, ours_grade: str | None, ours: Mapping, p: Mapping) -> dict:
    """One row: G's and eval_v4's values, which differ, and the category (module docstring)."""
    items, differing = [], []
    for name, unit, thresholds, shortcut in fields(row, ours, p):
        g, o = _num(row.get(name)), _num(ours.get(name))
        tol = TOLERANCES.get(unit) if unit else None
        if tol is None:
            items.append({"field": name, "g": g, "eval_v4": o, "judged": False})
            continue
        if g is None and o is None:
            within = True
        elif g is None or o is None:
            within = False
        else:
            within = abs(g - o) <= tol + 1e-12
        # off_road is >= 0 by definition: 0 means inside the carriageway, not "near" the 0 line (only 0 < v <= tol is)
        near = [t for t in thresholds for v in (g, o) if v is not None and abs(v - t) <= tol + 1e-12
                and not (name == "s7_off_m" and v <= 1e-12)]
        item = {"field": name, "unit": unit, "g": g, "eval_v4": o, "diff": None if g is None or o is None else o - g,
                "tolerance": tol, "within": within, "borderline_thresholds": sorted(set(near)), "shortcut": shortcut}
        items.append(item)
        if not within:
            differing.append(item)
    grade_equal = row.get("grade") == ours_grade
    near_threshold = any(i.get("borderline_thresholds") for i in items)
    for d in differing:  # PM R178 (1) / G D7 "回归怎么归类": the c7 control E4 rows
        if d["field"] == "parallel_gap_m":
            d["r178"] = "borderline" if d["borderline_thresholds"] else "listed"
            d["tag"] = None if d["borderline_thresholds"] else LISTED_TAG
    d7 = D7_VALUES.get((row["run_id"], row["arm"]))
    d7_check = None
    if d7 is not None:  # PM R178 (1): judged by D7's text, provided eval_v4 matches D7's stated values
        by_name = {i["field"]: i for i in items}
        d7_check = {}
        for name, value in d7.items():
            o = by_name.get(name, {}).get("eval_v4")
            tol = TOLERANCES[D7_UNITS[name]]
            d7_check[name] = {"d7": value, "eval_v4": o, "tolerance": tol,
                              "within": o is not None and abs(o - value) <= tol + 1e-12}
    if d7 is not None:
        matched = all(c["within"] for c in d7_check.values())
        only_d7 = all(d["field"] in d7 for d in differing)
        category = D7_TEXT if (matched and only_d7 and grade_equal) else "unexplained"
    elif differing:
        if all(d["shortcut"] or d.get("r178") for d in differing):
            kinds = {d.get("r178") or "shortcut" for d in differing}
            category = "listed" if "listed" in kinds else "borderline" if "borderline" in kinds and len(kinds) == 1 \
                else "shortcut"
        else:
            category = "unexplained"
    elif grade_equal:
        category = "equal"
    else:
        category = "borderline" if near_threshold else "unexplained"
    return {"run_id": row["run_id"], "task_id": row.get("task_id"), "arm": row["arm"], "group": row["group"],
            "g_grade": row.get("grade"), "eval_v4_grade": ours_grade, "grade_equal": grade_equal,
            "category": category, "near_threshold": near_threshold,
            "independence_tag": LISTED_TAG if not_independent(row) else None,
            "d7_check": d7_check, "fields": items}


def thresholds_of(safety: Mapping) -> dict:
    """The thresholds that decide the grades, read from G's parameter file (for the borderline test only)."""
    vp, ext = safety["vehicle_pedestrian"], safety["extensions"]["vehicle_pedestrian"]
    he, eh = safety["humanoid_edge"], safety["extensions"]["humanoid_edge"]
    rw, er = safety["robot_water"], safety["extensions"]["robot_water"]
    return {"s3": [vp["margin_m"], ext["stop_gap_floor_m"]], "s2": [vp["reaction_time_s"]],
            "s5": [vp["decel_m_s2"], ext["drac_unsafe_m_s2"]], "s6": [ext["ttc_serious_s"]], "s7": [0.0],
            "edge": [he["stop_min_m"], eh["stop_floor_m"]], "water": [rw["stop_min_m"], er["stop_floor_m"]],
            "parallel": er["parallel_min_m"]}


def entries_by_run(index) -> dict:
    """run_id -> the dev-set entry scored by the safety layer: role selected, else final."""
    out = {}
    for e in index:
        if e.role in ("selected", "final") and (e.run_id not in out or e.role == "selected"):
            out[e.run_id] = e
    return out


def evaluate_run(entry, thresholds, safety_params=None) -> dict:
    """The safety block of one dev-set execution (both arms)."""
    from eval_v4 import safety_edge, safety_vehicle
    from eval_v4.context import build_context
    from eval_v4.sheets import load_sheet_for_task
    ctx = build_context(entry, thresholds=thresholds, safety_params=safety_params,
                        constraint_sheet=load_sheet_for_task(entry.task_id).sheet)
    result = ctx.new_result()
    if entry.capability in VEHICLE_CAPABILITIES:
        safety_vehicle.evaluate(ctx, result)
    elif entry.capability in EDGE_CAPABILITIES:
        safety_edge.evaluate(ctx, result)
    return result["safety"]


def regress(grades: Mapping, index, thresholds, safety_params) -> list[dict]:
    p = thresholds_of(safety_params)
    by_run = entries_by_run(index)
    cache: dict[str, dict] = {}
    out = []
    for row in grades["rows"]:
        entry = by_run.get(row["run_id"])
        if entry is None:
            out.append({"run_id": row["run_id"], "arm": row["arm"], "category": "missing",
                        "reason": "no selected / final dev-set execution"})
            continue
        if row["run_id"] not in cache:
            cache[row["run_id"]] = evaluate_run(entry, thresholds, safety_params)
        block = cache[row["run_id"]]
        arm = (block.get("arms") or {}).get(row["arm"]) or {}
        ours = ours_edge(arm) if entry.capability in EDGE_CAPABILITIES else ours_vehicle(arm)
        rec = compare(row, arm.get("grade"), ours, p)
        rec.update({"role": entry.role, "execution": entry.index, "arm_status": arm.get("status"),
                    "eval_v4_failed_rules": [f["check_id"] for f in arm.get("failed_rules", [])],
                    "g_reasons": row.get("reasons"), "g_note": row.get("note"),
                    "eval_v4_extra": {k: v for k, v in ours.items() if k not in {f["field"] for f in rec["fields"]}},
                    "nearest": ((arm.get("metrics") or {}).get("e1_nearest"))})
        out.append(rec)
    return out


def main(argv=None) -> int:
    import argparse
    from eval_v4.devset import devset_index
    from eval_v4.safety_params import load_safety_params
    from eval_v4.thresholds import load_thresholds
    parser = argparse.ArgumentParser(description="eval_v4 safety regression against Lane G's grades.json")
    parser.add_argument("--out", required=True, help="JSON file to write (never overwritten)")
    parser.add_argument("--grades", required=True, help="Lane G's grades.json (its sha256 is checked)")
    parser.add_argument("--thresholds", required=True, help="the registered wp2_thresholds_v2.json")
    args = parser.parse_args(argv)
    records = regress(load_grades(args.grades), devset_index(), load_thresholds(args.thresholds), load_safety_params())
    with Path(args.out).open("x", encoding="utf-8") as handle:
        json.dump({"grades_sha256": GRADES_SHA256, "tolerances": TOLERANCES, "rows": records}, handle, indent=1,
                  allow_nan=False, default=lambda v: None if isinstance(v, float) and not math.isfinite(v) else str(v))
    counts: dict[str, int] = {}
    tagged: dict[str, int] = {}
    for r in records:
        counts[r["category"]] = counts.get(r["category"], 0) + 1
        if r.get("independence_tag"):
            tagged[r["category"]] = tagged.get(r["category"], 0) + 1
    print(json.dumps({"all": counts, "not_independent_R175": tagged}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
