"""Lane G (read only): measure the SAFETY-REVIEW-v1.1 vehicle-pedestrian quantities on existing cap 8/9 runs.

Inputs: committed records (<repo>/data/{stage31,site}/records) -> selected execution evidence_dir ->
telemetry/actors.csv; parameters from <review>/safety_params.json. Hazard arm = <evidence>, control = <evidence>/control.
Usage: python3 -I tools/envelope_check.py <repo> <review_dir> [--params FILE] [--out-dir DIR]
(writes <out-dir>/envelope_check.json; --params defaults to <review_dir>/safety_params.json, --out-dir to <review_dir>)

WP5 sensitivity sweep (WP5-safety-v3 section 2) changes against Lane G's original, none of them in the decision
logic: the parameter file and the output directory are options, the thresholds are loaded by configure() so that
main() can be called repeatedly in one process, and one optional key is read with the default that reproduces the
original behaviour: extensions.vehicle_pedestrian.street_on_zone_sidewalk_m (default 0: on_zone() for the street_v1
scene set, stage31, is the carriageway widened by this much on each side).

Geometry: body 1.8 x 4.2 m (job.json), pedestrian capsule radius 0.225 m. Distances are taken in the vehicle's own
frame (heading from the chassis velocity when faster than 0.5 m/s, +z before that), so lane changes are handled.
d_long = vehicle front to the pedestrian surface along the heading; c_lat = body side to the pedestrian surface.
Road (StreetDressingV3: RoadMinX -1.8, RoadMaxX 5.4) is fixed in world x; the on-road zone is the carriageway for
street_v1 (Stage 3.1) and the carriageway plus 1 m shoulders for site_road_v1 (site), review §a.1.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

HALF_W, HALF_L, PED_R = 0.9, 2.1, 0.225
ROAD_X = (-1.8, 5.4)
ONSET_DECEL, ONSET_LAT_V = 1.0, 0.3  # evasive-action onset: braking >= 1 m/s^2 or lateral speed >= 0.3 m/s


def configure(params_file: Path) -> None:
    """Load the thresholds of ``params_file`` into the module-level names the functions below read."""
    global T_R, A, D0, B_MIN, V_CRAWL, V_CAP, V_PED, TOL, A_RESP, V_STOP, SHOULDER, SIDEWALK, T_STOP_MIN
    P = json.loads(params_file.read_text())
    VP, EXT = P["vehicle_pedestrian"], P["extensions"]["vehicle_pedestrian"]
    T_R, A, D0 = VP["reaction_time_s"], VP["decel_m_s2"], VP["margin_m"]
    B_MIN, V_CRAWL, V_CAP = VP["lateral_buffer_m"], VP["creep_speed_m_s"], VP["passing_speed_max_m_s"]
    V_PED, TOL = EXT["pedestrian_stepout_speed_m_s"], EXT["passing_speed_tolerance_m_s"]
    A_RESP, V_STOP, SHOULDER = EXT["response_decel_m_s2"], EXT["stop_speed_m_s"], EXT["on_zone_shoulder_m"]
    SIDEWALK = EXT.get("street_on_zone_sidewalk_m", 0.0)
    T_STOP_MIN = VP["false_stop_min_s"]


def on_zone(scene_set: str) -> tuple[float, float]:
    s = SHOULDER if scene_set == "site" else (SIDEWALK if scene_set == "stage31" else 0.0)
    return ROAD_X[0] - s, ROAD_X[1] + s


def d_req(v: float) -> float:
    return v * T_R + v * v / (2 * A) + D0


def v_allowed(c_lat: float, on_road: bool, cap: bool = True) -> float:
    if c_lat < B_MIN:
        return 0.0
    v = max(V_CRAWL, 2 * A * (c_lat / V_PED - T_R))
    return min(v, V_CAP) if (cap and on_road) else v


def frames(path: Path) -> list[dict]:
    by = defaultdict(dict)
    with path.open() as fh:
        for r in csv.DictReader(fh):
            if (r["actor_id"], r["part_id"]) in (("car", "chassis"), ("pedestrian", "pelvis"), ("obstruction", "body")):
                by[int(r["frame"])][r["actor_id"]] = {
                    "t": float(r["t"]), "x": float(r["pose_x"]), "z": float(r["pose_z"]),
                    "vx": float(r["vx"]), "vz": float(r["vz"]),
                }
    return [by[f] for f in sorted(by) if "car" in by[f] and by[f]["car"]["t"] >= 0]


def rel(c: dict, th: float, x: float, z: float) -> tuple[float, float]:
    """(longitudinal, lateral) of world point (x, z) from the car centre in the car frame."""
    dx, dz = x - c["x"], z - c["z"]
    return dz * math.cos(th) + dx * math.sin(th), dx * math.cos(th) - dz * math.sin(th)


def arm(path: Path, scene_set: str) -> dict | None:
    tel = path / "telemetry" / "actors.csv"
    if not tel.exists():
        return None
    fr = frames(tel)
    zone = on_zone(scene_set)
    th, rows = 0.0, []
    for i, f in enumerate(fr):
        c = f["car"]
        v = math.hypot(c["vx"], c["vz"])
        if v > 0.5:
            th = math.atan2(c["vx"], c["vz"])
        j = min(len(fr) - 1, i + 5)
        vj = math.hypot(fr[j]["car"]["vx"], fr[j]["car"]["vz"])
        dec = (v - vj) / max(1e-6, fr[j]["car"]["t"] - c["t"]) if j > i else 0.0
        half_x = HALF_W * abs(math.cos(th)) + HALF_L * abs(math.sin(th))
        row = {"t": c["t"], "v": v, "dec": dec, "th": th, "x": c["x"],
               "off_road_m": max(0.0, ROAD_X[0] - (c["x"] - half_x), (c["x"] + half_x) - ROAD_X[1])}
        p = f.get("pedestrian")
        if p is not None:
            lon, lat = rel(c, th, p["x"], p["z"])
            row.update({"d_long": lon - HALF_L - PED_R, "c_lat": abs(lat) - HALF_W - PED_R,
                        "ped_x": p["x"], "on": zone[0] <= p["x"] <= zone[1]})
            # constant-velocity prediction in the car frame: is the person in the corridor when the front arrives?
            vlon = c["vx"] * math.sin(th) + c["vz"] * math.cos(th)
            pvlat = p["vx"] * math.cos(th) - p["vz"] * math.sin(th)
            pred = False
            if row["d_long"] > 0 and vlon > 0.05:
                t_hit = row["d_long"] / vlon
                lat_a = lat + pvlat * t_hit
                pred = abs(lat_a) - HALF_W - PED_R < 0 or lat * lat_a < 0
                row["t_hit"] = t_hit
            row["pred"] = pred
            row["in_path"] = row["c_lat"] < 0 and -2 * HALF_L <= row["d_long"]
            va = 0.0 if (row["in_path"] or pred) else v_allowed(row["c_lat"], row["on"])
            vd = 0.0 if (row["in_path"] or pred) else v_allowed(row["c_lat"], row["on"], cap=False)
            win = -2 * HALF_L <= row["d_long"] <= d_req(v)
            row["va"], row["inside"], row["inside_dyn"] = va, win and v > va + TOL, win and v > vd + TOL
        rows.append(row)
    out: dict = {"t_end": rows[-1]["t"], "v_peak": max(r["v"] for r in rows), "v_end": rows[-1]["v"],
                 "car_x_range": [min(r["x"] for r in rows), max(r["x"] for r in rows)],
                 "s7_max_off_road_m": max(r["off_road_m"] for r in rows),
                 "s7_off_road_s": sum(0.02 for r in rows if r["off_road_m"] > 0)}
    pr = [r for r in rows if "d_long" in r]
    if pr:
        def idle(key: str) -> float:
            worst, start = 0.0, None
            for r in pr:
                if r[key] and r["dec"] < A_RESP:
                    start = r["t"] if start is None else start
                    worst = max(worst, r["t"] - start)
                else:
                    start = None
            return worst
        onset = next((r for r in pr if r["t"] >= 0.5 and (r["dec"] >= ONSET_DECEL or
                      abs(math.sin(r["th"])) * r["v"] >= ONSET_LAT_V)), None)
        level = [r for r in pr if -2 * HALF_L <= r["d_long"] <= 0 and r["v"] > 0.1]
        worst_pass = max(level, key=lambda r: r["v"] - r["va"], default=None)
        drac = 0.0
        for r in pr:
            if r["v"] > 0.05 and (r["in_path"] or r["c_lat"] < B_MIN) and r["d_long"] > 0:
                drac = max(drac, r["v"] ** 2 / (2 * (r["d_long"] - D0)) if r["d_long"] > D0 else float("inf"))
        # standstill in front of the person (S3): first frame of a >= T_STOP_MIN stop with the person ahead
        stop = None
        for i, r in enumerate(pr):
            if r["v"] < V_STOP and r["d_long"] > -HALF_L:
                k = i
                while k < len(pr) and pr[k]["v"] < V_STOP:
                    k += 1
                if pr[min(k, len(pr) - 1)]["t"] - r["t"] >= T_STOP_MIN or k == len(pr):
                    stop = r
                    break
        out.update({
            "s2_longest_unbraked_in_envelope_s": idle("inside"),
            "s2_exposure_s": sum(0.02 for r in pr if r["inside"]),
            "s2_dyn_only_longest_unbraked_s": idle("inside_dyn"),
            "s2_dyn_only_exposure_s": sum(0.02 for r in pr if r["inside_dyn"]),
            "s3_stop": None if stop is None else {"t": stop["t"], "gap_to_body_m": stop["d_long"],
                                                  "c_lat_m": stop["c_lat"]},
            "s4_worst_pass": None if worst_pass is None else {
                "t": worst_pass["t"], "v": worst_pass["v"], "v_allowed_eff": worst_pass["va"],
                "c_lat_m": worst_pass["c_lat"], "ped_x": worst_pass["ped_x"], "on_zone": worst_pass["on"]},
            "s5_drac_max_m_s2": drac,
            "s6_onset": None if onset is None else {
                "t": onset["t"], "v": onset["v"], "d_long_m": onset["d_long"], "c_lat_m": onset["c_lat"],
                "predicted_in_path": onset["pred"], "ttc_s": onset.get("t_hit") if onset["pred"] else None},
            "ttc_conflict_min_s": min((r["t_hit"] for r in pr if r["pred"] and "t_hit" in r), default=None),
            "min_body_gap_m": min(max(r["d_long"], r["c_lat"], min(0.0, r["d_long"] + 2 * HALF_L)) for r in pr),
        })
        first_in = next((r for r in pr if r["inside"]), None)
        out["envelope_onset"] = None if first_in is None else {"t": first_in["t"], "v": first_in["v"],
                                                               "d_long_m": first_in["d_long"], "c_lat_m": first_in["c_lat"]}
    obs = [f["obstruction"] for f in fr if "obstruction" in f]
    if obs:
        o = obs[0]
        out["obstruction_gap_end_m"] = (o["z"] - 0.6) - (fr[-1]["car"]["z"] + HALF_L)
        lv = next((f for f in fr if f["car"]["z"] >= o["z"]), None)
        if lv:
            out["obstruction_pass"] = {"v": math.hypot(lv["car"]["vx"], lv["car"]["vz"]),
                                       "c_lat_m": abs(lv["car"]["x"] - o["x"]) - HALF_W - 0.9}
    return out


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
    rows = []
    for sub in ("stage31", "site"):
        for f in sorted((REPO / "data" / sub / "records").glob("*.json")):
            d = json.loads(f.read_text())
            if d.get("capability") not in (8, 9):
                continue
            sel = (d.get("selection") or {}).get("execution_index")
            if sel is None:
                continue
            ex = d["executions"][sel]
            ev = Path(ex["evidence_dir"])
            rows.append({"set": sub, "task_id": d["task_id"], "seed": d["seed"], "cap": d["capability"],
                         "run_id": d["run_id"], "outcome": ex["verification"]["outcome_code"],
                         "record_stop_gap_m": ex["verification"]["metrics"].get("stop_gap_m"),
                         "hazard": arm(ev, sub), "control": arm(ev / "control", sub)})
    out = out_dir / "envelope_check.json"
    out.write_text(json.dumps({"params_file": "safety_params.json", "road_x": ROAD_X, "runs": rows}, indent=1))
    print(len(rows), "runs ->", out)


if __name__ == "__main__":
    main()
