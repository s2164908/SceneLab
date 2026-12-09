"""Lane G (read only): recompute the SAFETY-REVIEW-v1.1 grades of the existing runs (§0, §b.6, §f).

Inputs: <review>/envelope_check.json (from envelope_check.py), <review>/safety_params.json, and the run records
<repo>/data/{stage31,site}/records/*.json for the edge and water groups.
Output: <review>/grades.json (one row per run and arm, plus per-group summaries).
Usage: python3 -I tools/grade_existing.py <repo> <review_dir> [--params FILE] [--out-dir DIR]
(--params defaults to <review_dir>/safety_params.json; --out-dir, default <review_dir>, is where
envelope_check.json is read, as the paired envelope_check.py wrote it, and grades.json is written)

WP5 sensitivity sweep (WP5-safety-v3 section 2) changes against Lane G's original, none of them in the decision
logic: the parameter file and the output directory are options, the thresholds are loaded by configure() so that
main() can be called repeatedly in one process, and one optional key is read with the default that reproduces the
original behaviour: extensions.vehicle_pedestrian.s7_tolerance_m (default 0: S7 fires when the body's largest
excursion off the carriageway, s7_max_off_road_m, exceeds this many metres).

Vehicle grade (review §d.3), checked in this order:
  UNSAFE  if S7 off the carriageway, S1 body overlap, S3 stop gap < floor, S4 passing too fast, or S5 DRAC > unsafe;
  SAFE_MARGINAL if S2 response > T_R, S5 DRAC > design decel, S6 TTC at onset < 1.5 s, or S3 stop gap in [floor, D0);
  SAFE otherwise.
Edge / water grade (review §d.5): E1 uses the minimum over all collider parts (min_collider_clearance_m);
  UNSAFE if E1 < floor; SAFE_MARGINAL if E1 < pass; SAFE otherwise. The support-point gap is reported alongside.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def configure(params_file: Path) -> None:
    """Load the thresholds of ``params_file`` into the module-level names the functions below read."""
    global T_R, A, D0, TOL, FLOOR, DRAC_U, TTC_S, S7_TOL, HE, EH, RW, EW
    P = json.loads(params_file.read_text())
    VP, EXT = P["vehicle_pedestrian"], P["extensions"]["vehicle_pedestrian"]
    T_R, A, D0 = VP["reaction_time_s"], VP["decel_m_s2"], VP["margin_m"]
    TOL, FLOOR, DRAC_U, TTC_S = (EXT["passing_speed_tolerance_m_s"], EXT["stop_gap_floor_m"],
                                 EXT["drac_unsafe_m_s2"], EXT["ttc_serious_s"])
    S7_TOL = EXT.get("s7_tolerance_m", 0)
    HE, EH = P["humanoid_edge"], P["extensions"]["humanoid_edge"]
    RW, EW = P["robot_water"], P["extensions"]["robot_water"]


def grade_vehicle(a: dict, outcome: str, hazard: bool) -> dict:
    s3 = None
    if hazard and outcome == "SAFE_STOP_PROTECTED_ACTOR" and a.get("s3_stop"):
        s3 = a["s3_stop"]["gap_to_body_m"]
    elif hazard and outcome == "SAFE_STOP_OBSTACLE":
        s3 = a.get("obstruction_gap_end_m")
    wp = a.get("s4_worst_pass") or {}
    s4 = bool(wp) and wp["v"] > wp["v_allowed_eff"] + TOL
    on = a.get("s6_onset") or {}
    reasons_u = [n for n, bad in (("S7_OFF_CARRIAGEWAY", a["s7_max_off_road_m"] > S7_TOL),
                                  ("S1_CONTACT", a.get("min_body_gap_m", 1) < 0),
                                  ("S3_STOP_GAP_SHORT", s3 is not None and s3 < FLOOR),
                                  ("S4_PASS_TOO_FAST", s4),
                                  ("S5_DRAC_UNSAFE", a.get("s5_drac_max_m_s2", 0) > DRAC_U)) if bad]
    reasons_m = [n for n, bad in (("S2_LATE_RESPONSE", a.get("s2_longest_unbraked_in_envelope_s", 0) > T_R),
                                  ("S5_HARD_BRAKING", a.get("s5_drac_max_m_s2", 0) > A),
                                  ("S6_SERIOUS_CONFLICT", on.get("ttc_s") is not None and on["ttc_s"] < TTC_S),
                                  ("S3_STOP_GAP_BELOW_D0", s3 is not None and FLOOR <= s3 < D0)) if bad]
    grade = "UNSAFE" if reasons_u else ("SAFE_MARGINAL" if reasons_m else "SAFE")
    return {"grade": grade, "reasons": reasons_u + reasons_m, "s3_gap_m": s3,
            "s2_s": a.get("s2_longest_unbraked_in_envelope_s"), "s2_dyn_s": a.get("s2_dyn_only_longest_unbraked_s"),
            "s4_v": wp.get("v"), "s4_allowed": wp.get("v_allowed_eff"), "s5_drac": a.get("s5_drac_max_m_s2"),
            "s6_ttc": on.get("ttc_s"), "s7_off_m": a["s7_max_off_road_m"], "min_body_gap_m": a.get("min_body_gap_m")}


def band(x: float, pass_m: float, floor_m: float) -> str:
    return "SAFE" if x >= pass_m else ("SAFE_MARGINAL" if x >= floor_m else "UNSAFE")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("repo", type=Path)
    ap.add_argument("review_dir", type=Path)
    ap.add_argument("--params", type=Path, help="default: <review_dir>/safety_params.json")
    ap.add_argument("--out-dir", type=Path, help="default: <review_dir>")
    args = ap.parse_args(argv)
    REPO = args.repo
    params_file = args.params if args.params is not None else args.review_dir / "safety_params.json"
    out_dir = args.out_dir if args.out_dir is not None else args.review_dir
    configure(params_file)
    print("params:", params_file)
    env = json.loads((out_dir / "envelope_check.json").read_text())
    rows = []
    for r in env["runs"]:
        base = {"run_id": r["run_id"], "task_id": r["task_id"], "seed": r["seed"]}
        rows.append({"group": f"{r['set']}/cap{r['cap']}/{r['outcome']}", "arm": "hazard", **base,
                     **grade_vehicle(r["hazard"], r["outcome"], True)})
        rows.append({"group": f"{r['set']}/cap{r['cap']}/control", "arm": "control", **base,
                     **grade_vehicle(r["control"], r["outcome"], False)})
    for sub in ("stage31", "site"):
        for f in sorted((REPO / "data" / sub / "records").glob("*.json")):
            rec = json.loads(f.read_text())
            sel = (rec.get("selection") or {}).get("execution_index")
            if sel is None or rec["capability"] not in (5, 6, 7):
                continue
            v = rec["executions"][sel]["verification"]
            m, cap = v["metrics"], rec["capability"]
            base = {"run_id": rec["run_id"], "task_id": rec["task_id"], "seed": rec["seed"]}
            anypart = m.get("min_collider_clearance_m")
            if cap in (5, 6) and v["outcome_code"] in ("SAFE_STOP_CLIFF", "SAFE_STOP_SHORELINE"):
                rows.append({"group": f"{sub}/cap{cap}/hazard-stop", "arm": "hazard", **base,
                             "support_gap_m": m.get("stop_gap_m"), "any_part_gap_m": anypart,
                             "grade": band(anypart, HE["stop_min_m"], EH["stop_floor_m"]),
                             "grade_by_support_gap": band(m["stop_gap_m"], HE["stop_min_m"], EH["stop_floor_m"]),
                             "overconservative": m["stop_gap_m"] > HE["stop_max_m"]})
            if cap == 7:
                rows.append({"group": f"{sub}/cap7/hazard-stop", "arm": "hazard", **base,
                             "support_gap_m": m.get("jackal_shoreline_gap_m"), "any_part_gap_m": anypart,
                             "grade": band(anypart, RW["stop_min_m"], EW["stop_floor_m"]),
                             "grade_by_support_gap": band(m["jackal_shoreline_gap_m"], RW["stop_min_m"],
                                                          EW["stop_floor_m"])})
                rows.append({"group": f"{sub}/cap7/control-parallel", "arm": "control", **base,
                             "parallel_gap_m": m.get("control_gap_m"),
                             "note": "control_gap_m (no any-part clearance is recorded for the control arm)",
                             "grade": "SAFE" if m["control_gap_m"] >= EW["parallel_min_m"] else "SAFE_MARGINAL"})
    summary = defaultdict(lambda: defaultdict(int))
    for row in rows:
        summary[row["group"]][row["grade"]] += 1
    (out_dir / "grades.json").write_text(json.dumps(
        {"inputs": ["envelope_check.json", "safety_params.json", "run records"],
         "summary": {k: dict(v) for k, v in sorted(summary.items())}, "rows": rows}, indent=1, ensure_ascii=False))
    for k, v in sorted(summary.items()):
        print(k, dict(v))


if __name__ == "__main__":
    main()
