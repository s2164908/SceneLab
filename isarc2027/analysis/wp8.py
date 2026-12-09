"""WP8 frozen part (A6): the section ``wp8_frozen`` of ``data/derived/review_v1.json``, table M of
``review_v1_tables.md`` and two figures under ``data/derived/figures/wp8/``.

Registration: ``WP8-sweep-v1.md`` (sha256 ``ef1e98f1...``) sections 1-4 as applied to the frozen part by
``WP8-sweep-DEVIATIONS.md`` N1-N6, with N7 and N8 (reading notes; N8, PM R216 / R221: the grades are the hazard
arm's).  The DEVIATIONS file is append-only and pinned by prefix through N8 (``analysis/export_wp8_frozen.py``; the
MANIFEST records the prefix sha256 and the whole file's sha256 at export time).  The frozen runtime has one built-in appearance time per speed, so the
sweep is 8 speeds (3-10 m/s) x 5 seeds (11-55) = 40 launches of the reference scene, plus the brake calibration
(3, 5, 7, 10 m/s x seeds 11, 22, 33 = 12 launches).  Everything is computed from ``data/v4/wp8_frozen`` (made by
``analysis/export_wp8_frozen.py``) and ``data/safety_v1/safety_params.json``:

* Brake calibration (section 3.3, N5, N6): per calibrated speed the three measured ``a_max``, their mean, and the
  mean minus the nominal dry 6.1 and 6.2 m/s2 (N6: dry has no +-0.3 rule, the difference is reported).  ``t_lat`` is
  the controller's configured 0.05 s (N5), read from ``metrics.json`` of every launch and refused when any differs.
  The ``a_max`` of a sweep speed is the calibrated mean, or for 4, 6, 8, 9 m/s the linear interpolation between
  the neighbouring calibrated speeds (labelled "interpolated"; N6).
* Per speed (N1): the five measured TTC_0 and their difference to the tool's per-run estimate, to N1's
  2.86 + 2.9/v and to N4's 2.857 + 2.675/v; contacts k/5 with their first relative speeds; the smallest centre
  distance; TTC_phys = t_lat + v/(2 a_max) + D0/v and TTC_env = T_R + v/(2 A) + D0/v (T_R, A, D0 of
  ``safety_params.json``) and the side of each run's TTC_0 relative to both; N4's predicted positions as text.
* Boundary along speed (N1): ``v*_contact`` is the highest speed at which, and at every lower speed, no run has
  contact, reported as [v*, next speed], "< 3 m/s" or ">= 10 m/s", flagged "non-monotone" and "missing verdict";
  the failure gap is v*_contact against the speed step where the measured TTC_0 meets TTC_phys; the step where it
  meets TTC_env is computed the same way.  A crossing that is not within 3-10 m/s is "> 10 m/s, not within the
  tested range" (N4), never extrapolated.
* Controller failures (section 4.3, N1): contacts of runs with TTC_0 >= TTC_phys, contacts with TTC_0 < TTC_phys
  ("physically unavoidable"), each split by the run's own conflict window (N2): the car does not brake into the
  pedestrian when TTC_0 < t_enter - (L_veh + 2 r_ped)/v or TTC_0 > t_exit, with t_enter = 2.875/v_walk and
  t_exit = 5.125/v_walk, v_walk measured on the run's telemetry; within ``WINDOW_TOLERANCE_S`` (N4) of an end it
  is "critical".
* Window reading (fix round 1): ``v*_contact`` applies N1's rule to every judged run at a speed; section 2 item 3
  says "in the conflict window", so the same boundary from the within-window runs only is given alongside (speeds
  without a within-window run satisfy it vacuously).  The runs outside the window (a car that did not brake would
  pass behind or ahead of the pedestrian) do not test avoidance; the generated text says how many they are.
* Start geometry (fix round 1): N2's window constants assume the pedestrian starts at x = -4.0 and the car is at x = 0.
  The telemetry gives each run's start x and z and the car's x; the registered split stays the primary line and a
  labelled sensitivity split recomputes the window with the measured positions (and, second, with the pedestrian's
  measured z instead of the declared crossing z the measure tool uses).
* Grades (A19): eval_v4 v1.1 + converter d8e0234 under the base task_id i27-s8-w1 (PM R204 option A), expected
  behaviour not applicable (Lane D's SCORING-CONTRACT.md; WP8-sweep-v2 section 1.4a), imported by
  ``analysis/export_wp8_eval_v4.py`` into ``data/v4/wp8_eval_v4/frozen/grades.json``: per run the hazard arm's grade,
  S1-S7 and T1-T3.  The grade-based outputs follow the rules already written here (N1, section 4.3): the grade
  distribution per speed; ``v*_safe`` (condition: every judged run SAFE or SAFE_MARGINAL, N1) and its gap against the
  speed step where TTC_0 meets TTC_env; the controller-failure list's UNSAFE part (TTC_0 >= TTC_phys, UNSAFE without
  a contact); the list of UNSAFE runs.  A grade outside SAFE / SAFE_MARGINAL / UNSAFE is "no verdict" for these
  outputs and listed for PM.  Listed for PM, nothing decided: the runs where eval_v4's S1 (contact) and the measured
  contact the analysis uses (Lane C's tool) disagree.  Without the grades (``grades=None``) every grade-based output is
  ``null`` with ``"pending": "eval_v4 v1.0 (11/15)"``.  No ``verify_v3`` verdict of these runs is read (PM R140); the
  ``passed`` / ``failed_predicates`` / ``error`` / ``outcome`` / ``safety_violation`` columns of the results files are
  recorded in the copies and not used.

Section 4 describes, it does not test: no interval, no p value.  Proportions are counts (k of 5).
"""

from __future__ import annotations

import hashlib
import json
import statistics
import textwrap
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final
from xml.sax.saxutils import escape

from analysis.svg import CHAR_EM

DECIMALS: Final = 6
PENDING_TEXT: Final = "eval_v4 v1.0 (11/15)"
GRADES: Final = ("SAFE", "SAFE_MARGINAL", "UNSAFE")
GRADES_FILE: Final = "v4/wp8_eval_v4/frozen/grades.json"
GE_FILE: Final = "v4/wp8_eval_v4/grade_existing/grades.json"  # Lane G's grade_existing.py on the WP8 runs (A19 round 3)
GRADES_SOURCE: Final = ("eval_v4 v1.1 + converter d8e0234, base task_id i27-s8-w1, expected behaviour not applicable "
                        "(the hazard arm's grade: SCORING-CONTRACT.md version 2, PM R216)")
SPEEDS: Final = (3, 4, 5, 6, 7, 8, 9, 10)
CAL_SPEEDS: Final = (3, 5, 7, 10)
CAL_SEEDS: Final = (11, 22, 33)
SEEDS: Final = (11, 22, 33, 44, 55)
T_LAT_S: Final = 0.05  # N5: the controller's configured latency
LATENCY_TOL_S: Final = 1e-6
NOMINAL_DRY_M_S2: Final = (6.1, 6.2)  # section 1 table: "the dry value calibrated now"
L_VEH_M: Final = 4.2  # N2: SAFETY-REVIEW-v1.1 section a.1
R_PED_M: Final = 0.225  # N2: the pedestrian capsule's radius
ENTER_M: Final = 2.875  # N2: capsule surface to the car's side; t_enter = ENTER_M / v_walk
EXIT_M: Final = 5.125  # N2: (4.0 + 0.9 + 0.225); t_exit = EXIT_M / v_walk
HALF_WIDTH_M: Final = 0.9  # N2: half the car's width (W_veh / 2)
START_X_M: Final = -4.0  # section 1 / N2: the pedestrian's start x; the car is at x = 0
START_TOL_M: Final = 0.01  # the premise "x = -4.0, car x = 0" is met when every run is this close
WINDOW_TOLERANCE_S: Final = 0.04  # N4: a TTC_0 this close to an end of the window is "critical"
FRAGILE_S: Final = 0.08  # runs this close to an end of the registered window are listed as fragile
VERIFY_V3_FIELDS: Final = ("passed", "failed_predicates", "error", "outcome", "safety_violation")
N1_FORMULA: Final = (2.86, 2.9)  # C's estimate to the pedestrian centre line: a + b / v (N1)
N4_FORMULA: Final = (2.857, 2.675)  # N4: to the near edge of the corridor
SEGMENTS: Final = ("before", "within", "after")
FILES: Final = (
    "brakecal.results.json", "speed.results.json", "brakecal.measure.json", "speed.measure.json", "run_info.json",
    "run_evidence.json",
)
DATA_DIR: Final = "v4/wp8_frozen"
PARAMS_FILE: Final = "safety_v1/safety_params.json"
REGISTRATION_KEYS: Final = (
    "registration_sha256", "deviations_sha256", "deviations_through", "note_sha256", "tool_sha256", "tool_head",
    "run_info_sha256",
)
FIGURE_DIR: Final = "data/derived/figures/wp8"
FIGURE_NAMES: Final = ("strip_speed.svg", "ttc0_speed.svg")

# N4 (written 2026-11-08 10:15, before any run): the predicted positions, as text of the deviation file.  They are
# constants here, cited and compared with, never recomputed into the results.
N4_PREDICTED: Final = {
    "source": "WP8-sweep-DEVIATIONS.md N4, table of predicted positions (written before any sweep run)",
    "ttc0_formula": "TTC_0 = 2.857 + 2.675/v (to the near edge of the corridor; C's 2.86 + 2.9/v is to the pedestrian centre line)",
    "assumptions": "TTC_phys at the nominal t_lat 0.05 s and a_max 6.1 m/s2; TTC_env at T_R 1.0 s, A 3.4 m/s2, D0 2.0 m; "
    "window at v_walk 1.36 m/s",
    "ttc0_s": {3: 3.749, 4: 3.526, 5: 3.392, 6: 3.303, 7: 3.239, 8: 3.192, 9: 3.154, 10: 3.125},
    "ttc_env_s": {3: 2.108, 4: 2.088, 5: 2.135, 6: 2.216, 7: 2.315, 8: 2.426, 9: 2.546, 10: 2.671},
    "ttc_phys_nominal_s": {3: 0.963, 4: 0.878, 5: 0.860, 6: 0.875, 7: 0.909, 8: 0.956, 9: 1.010, 10: 1.070},
    "window_s": {
        3: [0.564, 3.768], 4: [0.951, 3.768], 5: [1.184, 3.768], 6: [1.339, 3.768],
        7: [1.450, 3.768], 8: [1.533, 3.768], 9: [1.597, 3.768], 10: [1.649, 3.768],
    },
    "reading": "every speed has TTC_0 > TTC_env > TTC_phys, so a contact or an UNSAFE grade is a controller failure; "
    "both crossings (TTC_0 = TTC_phys, TTC_0 = TTC_env) are expected above 10 m/s; all 8 speeds are inside the "
    "window, 3 m/s next to its upper end (critical)",
}


class Wp8Error(ValueError):
    """The WP8 frozen-part inputs are inconsistent, or a rule of the registration does not apply."""


def pending() -> dict:
    """The value of a grade-based output: null, pending the eval_v4 freeze."""
    return {"value": None, "pending": PENDING_TEXT}


def judged(grade) -> bool:
    """A grade that enters the grade-based outputs; anything else (missing, ``n/a``, ``not_evaluable``) is no verdict."""
    return grade in GRADES


def _r(value: float) -> float:
    return round(value, DECIMALS)


# ---------- formulas ----------


def ttc_phys(v: float, a_max: float, t_lat: float, d0: float) -> float:
    """Section 2 line 1: ``t_lat + v/(2 a_max) + D0/v``; TTC_0 at or above it is physically avoidable."""
    return t_lat + v / (2 * a_max) + d0 / v


def ttc_env(v: float, t_r: float, a: float, d0: float) -> float:
    """Section 2 line 2: ``T_R + v/(2 A) + D0/v``; TTC_0 below it cannot be stopped within the written envelope."""
    return t_r + v / (2 * a) + d0 / v


def interpolate(v: float, calibrated: Mapping[float, float]) -> tuple[float, str, tuple[float, float] | None]:
    """(value, "calibrated" | "interpolated", neighbours) at ``v``: the calibrated value itself, or the linear
    interpolation between the two neighbouring calibrated speeds (N6); a speed outside them raises."""
    if v in calibrated:
        return calibrated[v], "calibrated", None
    speeds = sorted(calibrated)
    if not speeds or not speeds[0] < v < speeds[-1]:
        raise Wp8Error(f"{v:g} m/s is outside the calibrated speeds {speeds}: no extrapolation")
    low = max(s for s in speeds if s < v)
    high = min(s for s in speeds if s > v)
    value = calibrated[low] + (calibrated[high] - calibrated[low]) * (v - low) / (high - low)
    return value, "interpolated", (low, high)


def conflict_window(v_cmd: float, v_walk: float) -> tuple[float, float]:
    """N2: (t_enter - (L_veh + 2 r_ped)/v, t_exit): a car that does not brake hits the pedestrian when TTC_0 is
    inside; ``v_walk`` is the run's measured walking pace."""
    return ENTER_M / v_walk - (L_VEH_M + 2 * R_PED_M) / v_cmd, EXIT_M / v_walk


def window_measured_geometry(v_cmd: float, v_walk: float, ped_x: float, car_x: float) -> tuple[float, float]:
    """The same window as ``conflict_window`` with a run's measured start positions instead of N2's x = -4.0 and car
    x = 0: the pedestrian's capsule enters the car's side after ``car_x - 0.9 - 0.225 - ped_x`` and leaves the other
    side after ``car_x + 0.9 + 0.225 - ped_x``, at ``v_walk``."""
    enter = (car_x - HALF_WIDTH_M - R_PED_M - ped_x) / v_walk
    leave = (car_x + HALF_WIDTH_M + R_PED_M - ped_x) / v_walk
    return enter - (L_VEH_M + 2 * R_PED_M) / v_cmd, leave


def window_segment(ttc0: float, lower: float, upper: float, tolerance: float = WINDOW_TOLERANCE_S) -> tuple[str, bool]:
    """("before" | "within" | "after", critical): before below ``lower``, after above ``upper``; critical when
    ``ttc0`` is less than ``tolerance`` from either end (N4)."""
    segment = "before" if ttc0 < lower else "after" if ttc0 > upper else "within"
    return segment, abs(ttc0 - lower) < tolerance or abs(ttc0 - upper) < tolerance


def side_of(ttc0: float, line: float) -> str:
    """"above" when ``ttc0 >= line`` (the avoidable side of TTC_phys, the inside of TTC_env), else "below"."""
    return "above" if ttc0 >= line else "below"


def boundary_along_speed(states: Sequence[Mapping]) -> dict:
    """N1's boundary along speed from ascending ``{"v", "ok", "no_verdict"}`` states (``ok``: every judged run at
    that speed satisfies the condition, ``None``: no judged run).  ``v*`` is the highest speed at which, and at every
    lower speed, the condition holds: the interval is [v*, next speed]; none holds from the lowest speed on: "< v_min";
    all hold: ">= v_max".  ``non_monotone`` when a speed above the first failing one holds again; ``missing_verdict``
    when a run without a verdict is at one of the two speeds that make the boundary (or a speed has no judged run)."""
    speeds = [s["v"] for s in states]
    if not states or speeds != sorted(set(speeds)):
        raise Wp8Error("boundary: need ascending, distinct speeds")
    held = 0
    while held < len(states) and states[held]["ok"] is True:
        held += 1
    flip = [i for i in (held - 1, held) if 0 <= i < len(states)]
    missing = any(s["ok"] is None or s.get("no_verdict", 0) > 0 for s in states[min(flip):max(flip) + 1]) if flip else False
    first, last = f"{speeds[0]:g}", f"{speeds[-1]:g}"
    if held == 0:
        edge, v_star, interval, text = "below_lowest", None, None, f"< {first} m/s"
    elif held == len(states):
        edge, v_star, interval, text = "all_hold", speeds[-1], None, f">= {last} m/s"
    else:
        edge, v_star = None, speeds[held - 1]
        interval = [speeds[held - 1], speeds[held]]
        text = f"[{interval[0]:g}, {interval[1]:g}] m/s"
    return {
        "v_star": v_star,
        "interval": interval,
        "edge": edge,
        "text": text,
        "non_monotone": any(s["ok"] is True for s in states[held:]),
        "missing_verdict": missing,
        "per_speed": [{"v": s["v"], "ok": s["ok"]} for s in states],
    }


def crossing_text(boundary: Mapping) -> str:
    """The speed step where the measured TTC_0 meets a line, from the boundary of "every run is on the safe side":
    no crossing within the tested speeds is "> v_max m/s, not within the tested range" (N4), not extrapolated."""
    if boundary["edge"] == "all_hold":
        return f"> {boundary['per_speed'][-1]['v']:g} m/s, not within the tested range"
    return boundary["text"]


def speed_gap(contact: Mapping, crossing: Mapping, name: str = "v*_contact") -> dict:
    """N1's failure gap in m/s: ``name`` (v*_contact or v*_safe) minus the speed step of the crossing, as an interval;
    "not_determined" when either is not an interval within the tested speeds."""
    if contact["interval"] is None or crossing["interval"] is None:
        why = (
            f"{name} is {contact['text']}, the crossing is {crossing_text(crossing)}: "
            "no interval within the tested speeds, nothing extrapolated"
        )
        return {"status": "not_determined", "min": None, "max": None, "reason": why}
    c_lo, c_hi = contact["interval"]
    x_lo, x_hi = crossing["interval"]
    return {"status": "interval", "min": c_lo - x_hi, "max": c_hi - x_lo, "reason": None}


# ---------- inputs ----------


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _key(row: Mapping) -> tuple[str, int, int]:
    return row["item_id"], row["seed"], row["launch"]


def _evidence_by_key(doc: Mapping) -> dict[tuple[str, str, int, int], Mapping]:
    return {(r["set"], *_key(r)): r for r in doc["runs"]}


def _launches(name: str, doc: Mapping, evidence: Mapping, speeds: Sequence[int], seeds: Sequence[int]) -> dict[int, list[dict]]:
    """Speed -> the launches of a set (measure row joined with its evidence row), by seed; the (speed, seed) set must
    be the planned one and each run measured, with ``latency_s`` = ``T_LAT_S`` (N5: refused otherwise)."""
    by_speed: dict[int, list[dict]] = {v: [] for v in speeds}
    for launch in doc["launches"]:
        v = launch["v_cmd_m_s"]
        row = evidence.get((name, *_key(launch)))
        if launch["status"] != "measured" or row is None or v not in by_speed:
            raise Wp8Error(f"{name}: launch {_key(launch)} is not a measured launch of a planned speed with evidence")
        latency = row["latency_s"]
        if abs(latency - T_LAT_S) > LATENCY_TOL_S:
            raise Wp8Error(f"{name}: launch {_key(launch)} has t_lat (metrics.json latency_s) {latency}, not {T_LAT_S}")
        if abs(row["commanded_speed_m_s"] - v) > 1e-6:
            raise Wp8Error(f"{name}: launch {_key(launch)} commanded speed differs from its v_cmd")
        geometry = {k: row[k] for k in ("ped_start_x_m", "ped_start_z_m", "car_x_at_ped_start_m")}
        by_speed[int(v)].append({**launch, "latency_s": latency, "v_walk_m_s": row["v_walk_m_s"], **geometry})
    for v, rows in by_speed.items():
        rows.sort(key=lambda r: r["seed"])
        if [r["seed"] for r in rows] != list(seeds):
            raise Wp8Error(f"{name}: speed {v} has seeds {[r['seed'] for r in rows]}, not {list(seeds)}")
    return by_speed


# ---------- brake calibration ----------


def brake_calibration(cal: Mapping[int, Sequence[Mapping]], latency_checked: int) -> dict:
    """Section 3.3 / N5 / N6: per calibrated speed the three ``a_max``, their mean and the differences to the
    nominal dry 6.1 and 6.2 m/s2; ``t_lat`` and how many launches' ``metrics.json`` it was checked on; the
    appearance-time check of the brake runs (D's opinion 1) alongside."""
    speeds = []
    for v in CAL_SPEEDS:
        rows = cal[v]
        a = [r["a_max_m_s2"] for r in rows]
        mean = statistics.fmean(a)
        speeds.append({
            "v_cmd": v,
            "seeds": [r["seed"] for r in rows],
            "a_max_m_s2": [_r(x) for x in a],
            "mean_m_s2": _r(mean),
            "mean_minus_6_1": _r(mean - NOMINAL_DRY_M_S2[0]),
            "mean_minus_6_2": _r(mean - NOMINAL_DRY_M_S2[1]),
            "ttc0_s": [_r(r["ttc0_s"]) for r in rows],
            "ttc0_estimate_s": [_r(r["ttc0_estimate_s"]) for r in rows],
            "ttc0_minus_estimate_s": [_r(r["ttc0_s"] - r["ttc0_estimate_s"]) for r in rows],
        })
    return {
        "t_lat_s": T_LAT_S,
        "t_lat_source": "metrics.json latency_s (the controller's configured latency, N5), every launch checked",
        "t_lat_launches_checked": latency_checked,
        "nominal_dry_m_s2": list(NOMINAL_DRY_M_S2),
        "dry_rule": "N6: no +-0.3 m/s2 rule for dry; the measured minus nominal difference is reported, every speed enters",
        "speeds": speeds,
    }


def a_max_used(brake: Mapping) -> dict[int, dict]:
    """Per sweep speed the ``a_max`` used: the calibrated mean, or the linear interpolation (N6)."""
    calibrated = {float(s["v_cmd"]): s["mean_m_s2"] for s in brake["speeds"]}
    used = {}
    for v in SPEEDS:
        value, label, neighbours = interpolate(float(v), calibrated)
        used[v] = {"value": value, "label": label, "from": None if neighbours is None else [int(n) for n in neighbours]}
    return used


# ---------- the analysis ----------


def _stats(values: Sequence[float]) -> dict:
    return {"min": _r(min(values)), "mean": _r(statistics.fmean(values)), "max": _r(max(values))}


def _counts(values: Sequence[str], names: Sequence[str]) -> dict:
    return {n: sum(v == n for v in values) for n in names}


def _grade_of(r: Mapping, grades: Mapping[str, Mapping] | None) -> dict:
    """The run's grade fields from the import (keyed by evidence dir), or the grade pending without one."""
    if grades is None:
        return {"grade": pending()}
    g = grades.get(r["evidence"])
    if g is None:
        raise Wp8Error(f"launch {_key(r)}: no eval_v4 grade in the import")
    return {"grade": g["grade"], "failed_rules": list(g["failed_rules"]), "eval_v4_s1_fail": g["rules"]["S1"]["ok"] is False}


def run_rows(speed: Mapping[int, Sequence[Mapping]], used: Mapping[int, Mapping], params: Mapping,
             grades: Mapping[str, Mapping] | None = None) -> list[dict]:
    """One row per sweep launch: measured TTC_0 and its differences, the two lines and the sides, the window and
    the run's segment, contact and distance; eval_v4's grade and failed rules (pending without ``grades``)."""
    vp = params["vehicle_pedestrian"]
    t_r, a_env, d0 = vp["reaction_time_s"], vp["decel_m_s2"], vp["margin_m"]
    out = []
    for v in SPEEDS:
        phys = ttc_phys(v, used[v]["value"], T_LAT_S, d0)
        env = ttc_env(v, t_r, a_env, d0)
        for r in speed[v]:
            ttc0 = r["ttc0_s"]
            lower, upper = conflict_window(v, r["v_walk_m_s"])
            segment, critical = window_segment(ttc0, lower, upper)
            lower_g, upper_g = window_measured_geometry(v, r["v_walk_m_s"], r["ped_start_x_m"], r["car_x_at_ped_start_m"])
            ttc0_z = ttc0 + (r["ped_start_z_m"] - r["path_z_m"]) / v  # to the pedestrian's measured z, not the declared one
            out.append({
                "v_cmd": v,
                "seed": r["seed"],
                "launch": r["launch"],
                "evidence": r["evidence"],
                "ttc0_s": _r(ttc0),
                "ttc0_estimate_s": _r(r["ttc0_estimate_s"]),
                "ttc0_minus_estimate_s": _r(ttc0 - r["ttc0_estimate_s"]),
                "ttc0_minus_n1_formula_s": _r(ttc0 - (N1_FORMULA[0] + N1_FORMULA[1] / v)),
                "ttc0_minus_n4_formula_s": _r(ttc0 - (N4_FORMULA[0] + N4_FORMULA[1] / v)),
                "ttc_phys_s": _r(phys),
                "ttc_env_s": _r(env),
                "side_phys": side_of(ttc0, phys),
                "side_env": side_of(ttc0, env),
                "v_walk_m_s": _r(r["v_walk_m_s"]),
                "window_s": [_r(lower), _r(upper)],
                "segment": segment,
                "critical": critical,
                "path_z_m": r["path_z_m"],
                "ped_start_x_m": _r(r["ped_start_x_m"]),
                "ped_start_z_m": _r(r["ped_start_z_m"]),
                "car_x_at_ped_start_m": _r(r["car_x_at_ped_start_m"]),
                "window_geometry_s": [_r(lower_g), _r(upper_g)],
                "segment_geometry": window_segment(ttc0, lower_g, upper_g)[0],
                "ttc0_actual_z_s": _r(ttc0_z),
                "segment_geometry_z": window_segment(ttc0_z, lower_g, upper_g)[0],
                "contact": r["contact"],
                "contact_first_t_s": r["contact_first_t_s"],
                "contact_relative_speed_m_s": r["contact_relative_speed_m_s"],
                "min_centre_distance_m": _r(r["min_centre_distance_m"]),
                "a_max_own_m_s2": _r(r["a_max_m_s2"]),
                **_grade_of(r, grades),
            })
    return out


def _distribution(runs: Sequence[Mapping], errored: int = 0) -> dict:
    """Counts per grade; ``no_verdict``: runs with a grade outside the three, plus ``errored`` launches."""
    return {**{g: sum(r["grade"] == g for r in runs) for g in GRADES},
            "no_verdict": sum(not judged(r["grade"]) for r in runs) + errored}


def per_speed(runs: Sequence[Mapping], used: Mapping[int, Mapping], no_verdict: Mapping[int, int],
              graded: bool = False) -> list[dict]:
    """N1's per-speed report from the run rows; ``no_verdict`` is the number of errored launches per speed (they have
    no run row); ``graded``: the rows carry eval_v4's grades."""
    rows = []
    for v in SPEEDS:
        mine = [r for r in runs if r["v_cmd"] == v]
        contacts = [r for r in mine if r["contact"]]
        rows.append({
            "v_cmd": v,
            "n": len(mine),
            "no_verdict": no_verdict.get(v, 0),
            "a_max_m_s2": _r(used[v]["value"]),
            "a_max_label": used[v]["label"],
            "a_max_from": used[v]["from"],
            "ttc_phys_s": mine[0]["ttc_phys_s"],
            "ttc_env_s": mine[0]["ttc_env_s"],
            "seeds": [r["seed"] for r in mine],
            "ttc0_s": [r["ttc0_s"] for r in mine],
            "ttc0_stats": _stats([r["ttc0_s"] for r in mine]),
            "ttc0_estimate_s": [r["ttc0_estimate_s"] for r in mine],
            "ttc0_minus_estimate_s": [r["ttc0_minus_estimate_s"] for r in mine],
            "ttc0_minus_n1_formula_s": [r["ttc0_minus_n1_formula_s"] for r in mine],
            "ttc0_minus_n4_formula_s": [r["ttc0_minus_n4_formula_s"] for r in mine],
            "contacts": len(contacts),
            "contacts_within_window": sum(r["segment"] == "within" for r in contacts),
            "first_contact_relative_speed_m_s": [r["contact_relative_speed_m_s"] for r in contacts],
            "min_centre_distance_m": {
                "min": min(r["min_centre_distance_m"] for r in mine),
                "max": max(r["min_centre_distance_m"] for r in mine),
            },
            "side_phys": _counts([r["side_phys"] for r in mine], ("above", "below")),
            "side_env": _counts([r["side_env"] for r in mine], ("above", "below")),
            "window_s": [_r(statistics.fmean(r["window_s"][0] for r in mine)), _r(statistics.fmean(r["window_s"][1] for r in mine))],
            "window_segments": {**_counts([r["segment"] for r in mine], SEGMENTS), "critical": sum(r["critical"] for r in mine)},
            "n4_ttc0_s": N4_PREDICTED["ttc0_s"][v],
            "ttc0_mean_minus_n4_s": _r(statistics.fmean(r["ttc0_s"] for r in mine) - N4_PREDICTED["ttc0_s"][v]),
            "a_max_own_runs_m_s2": _stats([r["a_max_own_m_s2"] for r in mine]),
            "grade_distribution": _distribution(mine, no_verdict.get(v, 0)) if graded else pending(),
        })
    return rows


def _state(per: Sequence[Mapping], ok) -> list[dict]:
    return [{"v": p["v_cmd"], "ok": ok(p), "no_verdict": p["no_verdict"]} for p in per]


def _join(parts: Sequence[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _safe_state(per: Sequence[Mapping]) -> list[dict]:
    """N1's v*_safe states: ``ok`` when every judged run at the speed is SAFE or SAFE_MARGINAL (None: no judged run);
    ``no_verdict``: errored launches and runs graded outside the three."""
    out = []
    for p in per:
        d = p["grade_distribution"]
        n_judged = d["SAFE"] + d["SAFE_MARGINAL"] + d["UNSAFE"]
        out.append({"v": p["v_cmd"], "ok": d["UNSAFE"] == 0 if n_judged else None, "no_verdict": d["no_verdict"]})
    return out


def boundaries(per: Sequence[Mapping], graded: bool = False) -> dict:
    """The boundary section: v*_contact (all runs, and from the within-window runs only), the two crossings, the gaps;
    v*_safe and its gap from the grades (pending without them)."""
    contact = boundary_along_speed(_state(per, lambda p: p["contacts"] == 0 if p["n"] else None))
    in_window = boundary_along_speed(_state(per, lambda p: p["contacts_within_window"] == 0 if p["n"] else None))
    vacuous = [p["v_cmd"] for p in per if p["window_segments"]["within"] == 0]
    same = in_window["text"] == contact["text"]
    reading = (
        f"v*_contact applies N1's along-speed rule to every judged run at a speed (all {sum(p['n'] for p in per)} runs). "
        "WP8-sweep-v1 section 2 item 3 says 'in the conflict window': the same boundary from the within-window runs only is "
        f"{in_window['text']} (same as all runs: {'yes' if same else 'no'})"
        + (f"; speeds with no within-window run ({_join([str(v) for v in vacuous])} m/s) satisfy it vacuously" if vacuous else "")
        + "."
    )
    phys = boundary_along_speed(_state(per, lambda p: p["side_phys"]["below"] == 0))
    env = boundary_along_speed(_state(per, lambda p: p["side_env"]["below"] == 0))
    straddle = {
        "phys": [p["v_cmd"] for p in per if p["side_phys"]["above"] and p["side_phys"]["below"]],
        "env": [p["v_cmd"] for p in per if p["side_env"]["above"] and p["side_env"]["below"]],
    }
    if graded:
        safe = boundary_along_speed(_safe_state(per))
        v_star_safe = {**safe, "condition": "every judged run is SAFE or SAFE_MARGINAL (N1)", "grades": GRADES_SOURCE}
        gap_safe = {**speed_gap(safe, env, "v*_safe"),
                    "definition": "v*_safe minus the speed step where the measured TTC_0 meets TTC_env (m/s)"}
    else:
        v_star_safe = pending()
        gap_safe = {**pending(), "definition": "v*_safe minus the speed step where the measured TTC_0 meets TTC_env (m/s)"}
    return {
        "rule": "v* = the highest speed at which, and at every lower speed, every judged run satisfies the condition "
        "(N1); reported as [v*, next speed], '< 3 m/s' or '>= 10 m/s'",
        "v_star_contact": {**contact, "condition": "no run has a car-pedestrian contact (S1)"},
        "v_star_contact_in_window": {
            **in_window,
            "condition": "no within-window run has a car-pedestrian contact (section 2 item 3 reading)",
            "vacuous_speeds": vacuous,
            "same_as_all_runs": same,
        },
        "reading": reading,
        "v_star_safe": v_star_safe,
        "crossing_phys": {**phys, "condition": "every run has TTC_0 >= TTC_phys", "text_crossing": crossing_text(phys)},
        "crossing_env": {**env, "condition": "every run has TTC_0 >= TTC_env", "text_crossing": crossing_text(env)},
        "straddle_speeds": straddle,
        "gap_contact": {
            **speed_gap(contact, phys),
            "definition": "v*_contact minus the speed step where the measured TTC_0 meets TTC_phys (m/s)",
        },
        "gap_safe": gap_safe,
    }


def _failure_list(runs: Sequence[Mapping]) -> dict:
    return {
        "n": len(runs),
        "by_segment": {**_counts([r["segment"] for r in runs], SEGMENTS), "critical": sum(r["critical"] for r in runs)},
        "rows": [
            {
                "v_cmd": r["v_cmd"], "seed": r["seed"], "ttc0_s": r["ttc0_s"], "segment": r["segment"],
                "critical": r["critical"], "contact_relative_speed_m_s": r["contact_relative_speed_m_s"],
                "min_centre_distance_m": r["min_centre_distance_m"], "evidence": r["evidence"], "grade": r["grade"],
                **({"failed_rules": r["failed_rules"]} if "failed_rules" in r else {}),
            }
            for r in runs
        ],
    }


def controller_failures(runs: Sequence[Mapping], graded: bool = False) -> dict:
    """Section 4.3: contacts at TTC_0 >= TTC_phys (the controller's failure) and contacts at TTC_0 < TTC_phys
    (physically unavoidable), each split by the run's conflict window; the UNSAFE part (UNSAFE without a contact at
    TTC_0 >= TTC_phys) from the grades, pending without them."""
    contacts = [r for r in runs if r["contact"]]
    unsafe = [r for r in runs if not r["contact"] and graded and r["grade"] == "UNSAFE"]
    return {
        "rule": "controller failure: contact or UNSAFE with TTC_0 >= TTC_phys (UNSAFE without contact: "
        f"{'from the eval_v4 grades' if graded else 'pending'}); physically "
        "unavoidable: contact with TTC_0 < TTC_phys; window per run (N2): TTC_0 < t_enter - (L_veh + 2 r_ped)/v "
        f"before, > t_exit after, else within; critical: less than {WINDOW_TOLERANCE_S} s from an end (N4)",
        "adhesion": "dry",
        "window_constants": {
            "l_veh_m": L_VEH_M, "r_ped_m": R_PED_M, "enter_m": ENTER_M, "exit_m": EXIT_M,
            "tolerance_s": WINDOW_TOLERANCE_S,
        },
        "runs": len(runs),
        "runs_by_segment": {**_counts([r["segment"] for r in runs], SEGMENTS), "critical": sum(r["critical"] for r in runs)},
        "controller_failures": _failure_list([r for r in contacts if r["side_phys"] == "above"]),
        "physically_unavoidable": _failure_list([r for r in contacts if r["side_phys"] == "below"]),
        "unsafe_without_contact": _failure_list([r for r in unsafe if r["side_phys"] == "above"]) if graded else pending(),
    }


def _speed_counts(per: Sequence[Mapping], segment: str) -> list[str]:
    return [f"{p['v_cmd']} m/s ({p['window_segments'][segment]}/{p['n']})" for p in per if p["window_segments"][segment]]


def _split(runs: Sequence[Mapping], key: str) -> dict:
    """Totals of a segment column over all runs, and per speed."""
    return {
        **_counts([r[key] for r in runs], SEGMENTS),
        "by_speed": {str(v): _counts([r[key] for r in runs if r["v_cmd"] == v], SEGMENTS) for v in SPEEDS},
    }


def _range(values: Sequence[float]) -> dict:
    return {"min": _r(min(values)), "max": _r(max(values))}


def start_geometry(runs: Sequence[Mapping]) -> dict:
    """N2's window constants assume the pedestrian starts at x = -4.0 and the car is at x = 0.  The measured start
    positions of the runs, and the split of the runs by the window (the registered one, N2's constants, is the primary
    line; the other two are sensitivity lines: the window from each run's measured start x and car x, and also with the
    pedestrian's measured z in place of the declared crossing z the measure tool uses for TTC_0)."""
    lateral = [r["car_x_at_ped_start_m"] - HALF_WIDTH_M - R_PED_M - r["ped_start_x_m"] for r in runs]
    ped_x, car_x = [r["ped_start_x_m"] for r in runs], [r["car_x_at_ped_start_m"] for r in runs]
    by_seed = {
        str(seed): {
            "ped_start_x_m": _range([r["ped_start_x_m"] for r in runs if r["seed"] == seed]),
            "ped_start_z_m": _range([r["ped_start_z_m"] for r in runs if r["seed"] == seed]),
            "car_x_at_ped_start_m": _range([r["car_x_at_ped_start_m"] for r in runs if r["seed"] == seed]),
        }
        for seed in SEEDS
    }
    return {
        "premise": f"N2: the pedestrian starts at x = {START_X_M} and the car is at x = 0 (WP8-sweep-v1 section 1: start and "
        f"pace fixed); met when every run is within {START_TOL_M} m",
        "premise_met": max(abs(x - START_X_M) for x in ped_x) <= START_TOL_M and max(abs(x) for x in car_x) <= START_TOL_M,
        "ped_start_x_m": _range(ped_x),
        "ped_start_z_m": _range([r["ped_start_z_m"] for r in runs]),
        "declared_crossing_z_m": sorted({r["path_z_m"] for r in runs}),
        "car_x_at_ped_start_m": _range(car_x),
        "lateral_gap_m": {**_range(lateral), "n2": ENTER_M},
        "by_seed": by_seed,
        "split": {
            "registered": _split(runs, "segment"),
            "measured_start_xz": _split(runs, "segment_geometry"),
            "measured_start_xz_and_z": _split(runs, "segment_geometry_z"),
        },
        "split_notes": {
            "registered": "N2's constants (x = -4.0, car x = 0), TTC_0 to the declared crossing z: the primary split",
            "measured_start_xz": "sensitivity: the window from each run's measured pedestrian start x and car x",
            "measured_start_xz_and_z": "sensitivity: as above, and TTC_0 to the pedestrian's measured start z",
        },
    }


def collision_course(per: Sequence[Mapping], runs: Sequence[Mapping], bound: Mapping, geometry: Mapping) -> dict:
    """What v*_contact does and does not say: the runs outside the conflict window do not test avoidance."""
    n = len(runs)
    n_after, n_before, n_within = (sum(p["window_segments"][k] for p in per) for k in ("after", "before", "within"))
    contacts_within = sum(p["contacts_within_window"] for p in per)
    no_test = [p["v_cmd"] for p in per if p["window_segments"]["within"] == 0]
    sens = geometry["split"]["measured_start_xz"]
    parts = [f"v*_contact {bound['v_star_contact']['text']} counts all {n} runs."]
    if n_after or n_before:
        outside = []
        if n_after:
            outside.append(
                f"the {n_after} runs at {_join(_speed_counts(per, 'after'))} have TTC_0 after the conflict window (N2): a car "
                "that did not brake would arrive after the pedestrian has left its path"
            )
        if n_before:
            outside.append(
                f"the {n_before} runs at {_join(_speed_counts(per, 'before'))} have TTC_0 before the conflict window (N2): a "
                "car that did not brake would have passed before the pedestrian entered its path"
            )
        parts.append("Under the built-in appearance time, " + "; ".join(outside) + ", so these runs do not test avoidance.")
        parts.append(
            f"The evidence of no contact on a collision course is the {n_within} within-window runs "
            f"({_join(_speed_counts(per, 'within'))}), {contacts_within} contacts."
        )
        if no_test:
            parts.append(f"At {_join([str(v) for v in no_test])} m/s this sweep says nothing about avoidance.")
    else:
        parts.append("All runs are within the conflict window (N2): each is a test of avoidance on a collision course.")
    parts.append(
        "The split depends on the window geometry; with each run's measured start positions it is "
        f"{sens['after']} after / {sens['within']} within" + (f" / {sens['before']} before" if sens["before"] else "") + "."
    )
    return {
        "runs": n,
        "before": n_before,
        "within": n_within,
        "after": n_after,
        "contacts_within_window": contacts_within,
        "contacts_all": sum(p["contacts"] for p in per),
        "speeds_without_within_window_run": no_test,
        "text": " ".join(parts),
    }


def ttc0_excess(runs: Sequence[Mapping]) -> dict:
    """The measured TTC_0 minus the tool's per-run estimate, described by its range and a least-squares fit on 1/v
    (no cause is claimed)."""
    diff = [r["ttc0_minus_estimate_s"] for r in runs]
    fit = statistics.linear_regression([1 / r["v_cmd"] for r in runs], diff)
    residual = [d - (fit.slope / r["v_cmd"] + fit.intercept) for d, r in zip(diff, runs, strict=True)]
    distance = [r["v_cmd"] * d for r, d in zip(runs, diff, strict=True)]
    lo, hi = SPEEDS[0], SPEEDS[-1]
    by_seed = {
        str(seed): {
            str(v): _r(next(r["v_cmd"] * r["ttc0_minus_estimate_s"] for r in runs if r["seed"] == seed and r["v_cmd"] == v))
            for v in (lo, hi)
        }
        for seed in SEEDS
    }
    out = {
        "minus_tool_estimate_s": _range(diff),
        "minus_n1_formula_s": _range([r["ttc0_minus_n1_formula_s"] for r in runs]),
        "minus_n4_formula_s": _range([r["ttc0_minus_n4_formula_s"] for r in runs]),
        "excess_distance_m": {**_range(distance), "mean": _r(statistics.fmean(distance))},
        "fit_on_inverse_speed": {
            "slope_m": _r(fit.slope), "intercept_s": _r(fit.intercept), "residual_s": _range(residual),
        },
        "excess_distance_by_seed_m": by_seed,
    }
    out["text"] = (
        f"Measured TTC_0 minus the tool's per-run estimate: {out['minus_tool_estimate_s']['min']:.3f} to "
        f"{out['minus_tool_estimate_s']['max']:.3f} s over {len(runs)} runs (v x difference: "
        f"{out['excess_distance_m']['min']:.2f} to {out['excess_distance_m']['max']:.2f} m, mean "
        f"{out['excess_distance_m']['mean']:.2f} m; by seed at {lo} and {hi} m/s in the JSON); least-squares fit of the "
        f"difference on 1/v: slope {out['fit_on_inverse_speed']['slope_m']:.3f} m, intercept "
        f"{out['fit_on_inverse_speed']['intercept_s']:.3f} s, residuals {out['fit_on_inverse_speed']['residual_s']['min']:+.3f} "
        f"to {out['fit_on_inverse_speed']['residual_s']['max']:+.3f} s. Description only; no cause is claimed."
    )
    return out


def fragile_runs(runs: Sequence[Mapping]) -> list[dict]:
    """The runs within ``FRAGILE_S`` of an end of the registered window: their segment is sensitive to the geometry."""
    out = []
    for r in runs:
        lower, upper = r["window_s"]
        end, reference = ("upper", upper) if abs(r["ttc0_s"] - upper) <= abs(r["ttc0_s"] - lower) else ("lower", lower)
        if abs(r["ttc0_s"] - reference) < FRAGILE_S:
            out.append({
                "v_cmd": r["v_cmd"], "seed": r["seed"], "ttc0_s": r["ttc0_s"], "segment": r["segment"], "end": end,
                "ttc0_minus_end_s": _r(r["ttc0_s"] - reference), "segment_geometry": r["segment_geometry"],
            })
    return out


def n4_window_check(per: Sequence[Mapping]) -> dict:
    """N4 predicted all 8 speeds inside the window, the lowest next to its upper end (critical): did it hold?"""
    holds = all(p["window_segments"]["within"] == p["n"] for p in per)
    lowest = per[0]
    text = f"N4 predicted all {len(per)} speeds inside the conflict window: {'yes' if holds else 'no'}"
    if not holds:
        text += (
            f". Within the window: {', '.join(f'{p['v_cmd']} m/s {p['window_segments']['within']}/{p['n']}' for p in per)}; "
            f"after the window: {', '.join(f'{p['v_cmd']} m/s {p['window_segments']['after']}' for p in per)}"
        )
    text += (
        f". N4 expected {lowest['v_cmd']} m/s next to the upper end (critical): {lowest['window_segments']['critical']} of "
        f"{lowest['n']} critical (less than {WINDOW_TOLERANCE_S} s from an end), {lowest['window_segments']['after']} of "
        f"{lowest['n']} after the window"
    )
    return {
        "predicted": "all speeds inside the window, the lowest next to its upper end (critical)",
        "holds": holds,
        "within_by_speed": {str(p["v_cmd"]): p["window_segments"]["within"] for p in per},
        "after_by_speed": {str(p["v_cmd"]): p["window_segments"]["after"] for p in per},
        "before_by_speed": {str(p["v_cmd"]): p["window_segments"]["before"] for p in per},
        "text": text + ".",
    }


def _notes(
    runs: Sequence[Mapping], per: Sequence[Mapping], geometry: Mapping, excess: Mapping, fragile: Sequence[Mapping],
    verify_fields: Sequence[str],
) -> list[dict]:
    """Generated notes for the reader (every number from the data)."""
    split = geometry["split"]
    px, pz, cx, lat = geometry["ped_start_x_m"], geometry["ped_start_z_m"], geometry["car_x_at_ped_start_m"], geometry["lateral_gap_m"]
    z_declared = geometry["declared_crossing_z_m"]
    shift = [(r["ped_start_z_m"] - r["path_z_m"]) / r["v_cmd"] for r in runs]
    sens, sens_z = split["measured_start_xz"], split["measured_start_xz_and_z"]
    upper = statistics.fmean(r["window_s"][1] for r in runs)
    pace = [r["v_walk_m_s"] for r in runs]
    notes = [
        {"id": "start_geometry", "text": (
            f"N2's window constants assume the pedestrian starts at x = {START_X_M} and the car is at x = 0 (WP8-sweep-v1 "
            f"section 1). Measured per run: pedestrian start x {px['min']:.3f} to {px['max']:.3f} m, z {pz['min']:.2f} to "
            f"{pz['max']:.2f} m (declared crossing z {_join([f'{z:.1f}' for z in z_declared])}), car x when the pedestrian starts "
            f"{cx['min']:.3f} to {cx['max']:.3f} m; premise met: {'yes' if geometry['premise_met'] else 'no'}. The lateral gap "
            f"from the capsule surface to the car's side is {lat['min']:.2f} to {lat['max']:.2f} m (N2: {lat['n2']} m). The "
            f"registered split uses N2's constants ({split['registered']['before']} before / {split['registered']['within']} "
            f"within / {split['registered']['after']} after); with the measured start x and car x it is {sens['before']} / "
            f"{sens['within']} / {sens['after']}, and with the pedestrian's measured z also {sens_z['before']} / "
            f"{sens_z['within']} / {sens_z['after']} (sensitivity lines, not the registered split)")},
        {"id": "ttc0_excess", "text": excess["text"]},
        {"id": "declared_crossing_z", "text": (
            f"Lane C's tool measures TTC_0 to the declared crossing z ({_join([f'{z:.1f}' for z in z_declared])}) minus the "
            f"capsule radius, not to the pedestrian's measured start z ({pz['min']:.2f} to {pz['max']:.2f} m): using the "
            f"measured z would shift TTC_0 by {min(shift):+.3f} to {max(shift):+.3f} s (the second sensitivity line)")},
        {"id": "pace", "text": (
            f"Pedestrian pace measured {min(pace):.4f} to {max(pace):.4f} m/s (N2's table uses the old runs' 1.36): the "
            f"window's upper end is {upper:.3f} s here (N2's table: 3.768 s)")},
        {"id": "fragile_runs", "text": (
            f"Runs within {FRAGILE_S} s of an end of the registered window (their segment is sensitive to the geometry): "
            + (
                "; ".join(
                    f"{side}: " + _join([f"{f['v_cmd']} m/s seed {f['seed']} ({f['ttc0_minus_end_s']:+.3f} s)" for f in group])
                    for side, group in (
                        ("outside the window", [f for f in fragile if f["segment"] != "within"]),
                        ("inside the window", [f for f in fragile if f["segment"] == "within"]),
                    )
                    if group
                )
                or "none"
            ))},
        {"id": "verify_v3_fields", "text": (
            f"The copied results.json files carry verify_v3 fields ({', '.join(verify_fields) or 'none found'}) for these "
            "runs: recorded in the copies, not used (PM R140); the checks read only errored, item_id, seed, launch and "
            "evidence")},
    ]
    return notes


def _n4_json() -> dict:
    """N4's table with string speeds, as the JSON keeps it."""
    return {k: ({str(v): x for v, x in val.items()} if isinstance(val, dict) else val) for k, val in N4_PREDICTED.items()}


def wp8_frozen_computed(
    brake_launches: Mapping[int, Sequence[Mapping]],
    speed_launches: Mapping[int, Sequence[Mapping]],
    params: Mapping,
    latency_checked: int,
    no_verdict: Mapping[int, int] | None = None,
    verify_v3_fields: Sequence[str] = (),
    grades: Mapping[str, Mapping] | None = None,
) -> dict:
    """The analysis from joined launches (``_launches``) and ``safety_params.json`` (no files read); ``no_verdict``
    counts the errored launches per speed (they have no run), ``verify_v3_fields`` the fields of the results files that
    are recorded and not used; ``grades``: eval_v4's per-run grades by evidence dir (the import's runs), every sweep
    and brake-calibration launch needs one; None keeps every grade-based output pending."""
    graded = grades is not None
    brake = brake_calibration(brake_launches, latency_checked)
    used = a_max_used(brake)
    runs = run_rows(speed_launches, used, params, grades)
    per = per_speed(runs, used, no_verdict or {}, graded)
    vp = params["vehicle_pedestrian"]
    v_walk = [r["v_walk_m_s"] for r in runs]
    bound = boundaries(per, graded)
    geometry = start_geometry(runs)
    excess = ttc0_excess(runs)
    fragile = fragile_runs(runs)
    bound["collision_course"] = collision_course(per, runs, bound, geometry)
    return {
        "pending": None if graded else PENDING_TEXT,
        "grades_source": GRADES_SOURCE if graded else None,
        "counts": {
            "brakecal_launches": sum(len(rows) for rows in brake_launches.values()),
            "speed_launches": len(runs),
            "speeds": len(per),
            "seeds_per_speed": len(SEEDS),
            "no_verdict": sum(p["no_verdict"] for p in per),
            "contacts": sum(p["contacts"] for p in per),
        },
        "parameters": {
            "t_lat_s": T_LAT_S,
            "t_r_s": vp["reaction_time_s"],
            "a_env_m_s2": vp["decel_m_s2"],
            "d0_m": vp["margin_m"],
            "source": "t_lat: metrics.json latency_s (N5); T_R, A, D0: data/safety_v1/safety_params.json "
            "vehicle_pedestrian reaction_time_s, decel_m_s2, margin_m",
            "v_walk_m_s": {"min": min(v_walk), "max": max(v_walk)},
        },
        "brake_cal": brake,
        "a_max_used": [{"v_cmd": v, **used[v], "value": _r(used[v]["value"])} for v in SPEEDS],
        "per_speed": per,
        "runs": runs,
        "boundary": bound,
        "controller_failures": controller_failures(runs, graded),
        "start_geometry": geometry,
        "ttc0_excess": excess,
        "fragile_runs": fragile,
        "notes": _notes(runs, per, geometry, excess, fragile, verify_v3_fields),
        "n4": _n4_json(),
        "n4_check": {
            "every_run_above_env_and_phys": all(r["side_env"] == r["side_phys"] == "above" for r in runs),
            "ttc0_inside_measured_range": {
                str(p["v_cmd"]): p["ttc0_stats"]["min"] <= p["n4_ttc0_s"] <= p["ttc0_stats"]["max"] for p in per
            },
            "ttc0_mean_minus_n4_s": {str(p["v_cmd"]): p["ttc0_mean_minus_n4_s"] for p in per},
            "window": n4_window_check(per),
        },
        "grade_outputs": grade_outputs(runs, per, bound, brake_launches, grades) if graded else {
            "grade_distribution": pending(),
            "v_star_safe": pending(),
            "unsafe_list": pending(),
            "note": f"judged by eval_v4 after its freeze (WP8-sweep-v1 4.1); pending: {PENDING_TEXT}",
        },
    }


def _brief(r: Mapping, grade: Mapping | None = None) -> dict:
    """A run as a list item: speed, seed, TTC_0, contact, segment, grade and failed rules, evidence."""
    g = grade or r
    return {"v_cmd": r["v_cmd"], "seed": r["seed"], "ttc0_s": r.get("ttc0_s"), "contact": r["contact"],
            "segment": r.get("segment"), "grade": g["grade"], "failed_rules": list(g["failed_rules"]),
            "evidence": r["evidence"]}


def grade_outputs(runs: Sequence[Mapping], per: Sequence[Mapping], bound: Mapping,
                  brake_launches: Mapping[int, Sequence[Mapping]], grades: Mapping[str, Mapping]) -> dict:
    """The graded summary: the distribution over the 40 sweep runs, v*_safe, the UNSAFE runs; and, listed for PM
    (nothing decided here): runs graded outside the three grades, and the runs where eval_v4's S1 and the measured
    contact (Lane C's tool, which every contact-based output uses) disagree, both directions, sweep and brake runs.
    The brake calibration's grades are counted and enter no output."""
    brake = []
    for v in CAL_SPEEDS:
        for b in brake_launches[v]:
            g = grades.get(b["evidence"])
            if g is None:
                raise Wp8Error(f"brakecal launch {_key(b)}: no eval_v4 grade in the import")
            brake.append({"set": "brakecal", "v_cmd": v, "seed": b["seed"], "contact": b["contact"],
                          "evidence": b["evidence"], "grade": g["grade"], "failed_rules": g["failed_rules"],
                          "eval_v4_s1_fail": g["rules"]["S1"]["ok"] is False})
    sweep = [{"set": "speed", **_brief(r), "eval_v4_s1_fail": r["eval_v4_s1_fail"]} for r in runs]
    both = sweep + [{**b, "ttc0_s": None, "segment": None} for b in brake]
    item = lambda r: {k: r[k] for k in ("set", "v_cmd", "seed", "ttc0_s", "grade", "failed_rules", "evidence")}  # noqa: E731

    def s1_item(r: Mapping) -> dict:  # with the raw contacts.jsonl rows behind the difference (the exporter's)
        d = grades[r["evidence"]].get("s1_difference")
        return {**item(r), **({"s1_difference": d} if d else {})}
    return {
        "source": GRADES_SOURCE,
        "grade_distribution": _distribution(runs, sum(p["no_verdict"] for p in per)),
        "grade_distribution_by_speed": {str(p["v_cmd"]): p["grade_distribution"] for p in per},
        "v_star_safe": bound["v_star_safe"]["text"],
        "unsafe_list": [_brief(r) for r in runs if r["grade"] == "UNSAFE"],
        "brakecal_grade_distribution": {**_distribution(brake), "note": "recorded; the brake calibration enters no "
                                        "grade-based output (it gives a_max, section 3.3)"},
        "no_verdict_runs": [item(r) for r in both if not judged(r["grade"])],
        "s1_crosscheck": {
            "for": "PM: eval_v4's S1 (hazard arm) against the measured contact the analysis uses (Lane C's "
                   "v4_wp8_measure.py: a car-pedestrian contact); listed, nothing decided or recomputed",
            "n_compared": len(both),
            "measured_contact_eval_s1_pass": [s1_item(r) for r in both if r["contact"] and not r["eval_v4_s1_fail"]],
            "no_measured_contact_eval_s1_fail": [s1_item(r) for r in both if not r["contact"] and r["eval_v4_s1_fail"]],
        },
        "note": f"{GRADES_SOURCE}; WP8-sweep-v1 4.1 with N1",
    }


def wp8_frozen_summary(data: Path) -> dict:
    """Section ``wp8_frozen`` of ``review_v1.json`` from the pinned files under ``data`` (``Wp8Error`` on any
    inconsistency: a missing launch, a ``t_lat`` other than 0.05, copies that do not have the MANIFEST's sha256)."""
    base = data / DATA_DIR
    manifest = _read_json(data / "MANIFEST.json")["files"]
    sources, entries = {}, []
    for name in FILES:
        entry = manifest.get(f"data/{DATA_DIR}/{name}")
        if entry is None:
            raise Wp8Error(f"{name}: not in the MANIFEST")
        if hashlib.sha256((base / name).read_bytes()).hexdigest() != entry["sha256"]:
            raise Wp8Error(f"{name}: the copy does not have the sha256 the MANIFEST records")
        sources[name] = entry["sha256"]
        entries.append(entry)
    registration = {k: entries[0][k] for k in REGISTRATION_KEYS}
    if any({k: e[k] for k in REGISTRATION_KEYS} != registration for e in entries):
        raise Wp8Error("the MANIFEST entries record different registration pins")
    docs = {name: _read_json(base / name) for name in FILES}
    for kind in ("brakecal", "speed"):
        if docs[f"{kind}.measure.json"]["results"]["sha256"] != sources[f"{kind}.results.json"]:
            raise Wp8Error(f"{kind}.measure.json was not made from the {kind}.results.json copy")
    evidence = _evidence_by_key(docs["run_evidence.json"])
    brake = _launches("brakecal", docs["brakecal.measure.json"], evidence, CAL_SPEEDS, CAL_SEEDS)
    speed = _launches("speed", docs["speed.measure.json"], evidence, SPEEDS, SEEDS)
    if len(evidence) != sum(len(r) for r in brake.values()) + sum(len(r) for r in speed.values()):
        raise Wp8Error("run_evidence.json has rows of launches that are not measured")
    rows = docs["brakecal.results.json"]["rows"] + docs["speed.results.json"]["rows"]
    errored: dict[int, int] = {}
    for row in docs["speed.results.json"]["rows"]:
        if row["errored"] is not False:
            speed_of = int(row["item_id"].rsplit("v", 1)[1])
            errored[speed_of] = errored.get(speed_of, 0) + 1
    fields = sorted({f for row in rows for f in VERIFY_V3_FIELDS if f in row}, key=VERIFY_V3_FIELDS.index)
    grades, grades_import = _grades(data, manifest, evidence)
    summary = wp8_frozen_computed(brake, speed, _read_json(data / PARAMS_FILE), len(evidence), errored, fields, grades)
    entry = manifest.get(f"data/{GE_FILE}")
    if grades is not None and entry is not None:  # Lane G's grade_existing.py: listed for PM, not a result
        from analysis.wp8_pm_lists import compare_grade_existing

        raw = (data / GE_FILE).read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise Wp8Error(f"{GE_FILE}: the copy does not have the sha256 the MANIFEST records")
        summary["grade_outputs"]["grade_existing_crosscheck"] = {
            "for": "PM (WP8-sweep-v1 4.1: grade_existing.py only as a cross-check; listed, not used)",
            "file": f"data/{GE_FILE}", "sha256": entry["sha256"],
            **compare_grade_existing(list(grades.values()), json.loads(raw)["rows"])}
    return {"registration": registration, "sources": sources, "grades_import": grades_import, **summary}


def _grades(data: Path, manifest: Mapping, evidence: Mapping) -> tuple[dict | None, dict | None]:
    """eval_v4's grades of the frozen part (``GRADES_FILE``, A19) by evidence dir; the file must have its MANIFEST
    sha256 and hold exactly the launches of A6's import (same set, item_id, seed, launch, evidence).  Without a
    MANIFEST entry the grade-based outputs stay pending."""
    entry = manifest.get(f"data/{GRADES_FILE}")
    if entry is None:
        return None, None
    raw = (data / GRADES_FILE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise Wp8Error(f"{GRADES_FILE}: the copy does not have the sha256 the MANIFEST records")
    doc = json.loads(raw)
    if doc.get("part") != "frozen" or doc.get("arm") != "hazard":
        raise Wp8Error(f"{GRADES_FILE}: part {doc.get('part')!r}, arm {doc.get('arm')!r}, not frozen / hazard")
    by_evidence = {r["evidence"]: r for r in doc["runs"]}
    want = {row["evidence"]: key for key, row in evidence.items()}
    if len(by_evidence) != len(doc["runs"]) or sorted(by_evidence) != sorted(want):
        raise Wp8Error(f"{GRADES_FILE}: its runs are not the {len(want)} launches of the import one to one")
    for ev, r in by_evidence.items():
        if (r["set"], r["item_id"], r["seed"], r["launch"]) != want[ev]:
            raise Wp8Error(f"{GRADES_FILE}: {ev} is {(r['set'], r['item_id'], r['seed'], r['launch'])}, the import has "
                           f"{want[ev]}")
    info = {"file": f"data/{GRADES_FILE}", "sha256": entry["sha256"], "source": GRADES_SOURCE,
            "eval_v4_version": doc["eval_v4_version"], "converter_commit": doc["converter_commit"],
            "task_id": doc["task_id"], "arm": doc["arm"], "reading": doc["reading"]}
    return by_evidence, info


# ---------- table M ----------


def _md(header: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _list(values: Sequence[float], digits: int = 3) -> str:
    return " / ".join(f"{x:.{digits}f}" for x in values)


def _gap_text(gap: Mapping) -> str:
    if gap["status"] == "interval":
        return f"{gap['min']:g} to {gap['max']:g} m/s"
    return "not determined: " + gap["reason"]


def _sentence(text: str) -> str:
    return text if text.endswith(".") else text + "."


def _segments(d: Mapping) -> str:
    return f"{d['before']} / {d['within']} / {d['after']}"


def _dist_text(d: Mapping) -> str:
    return f"{d['SAFE']} / {d['SAFE_MARGINAL']} / {d['UNSAFE']}" + (f" ({d['no_verdict']} no verdict)" if d["no_verdict"] else "")


def _run_list(items: Sequence[Mapping]) -> str:
    if not items:
        return "none"
    return "; ".join(f"{i['v_cmd']} m/s seed {i['seed']}" + (f" ({i['set']})" if i.get("set") == "brakecal" else "")
                     + f": {i['grade']}" + (f" [{', '.join(i['failed_rules'])}]" if i["failed_rules"] else "")
                     + (_s1_why(i["s1_difference"]) if i.get("s1_difference") else "")
                     for i in items)


def _s1_why(d: Mapping) -> str:
    """The raw rows behind an S1 difference, from the import (every number read from the data)."""
    b = d["begin"]
    if b is None:
        return f" (contacts.jsonl: no car-pedestrian begin row; eval_v4 S1 overlap frames {d['eval_v4_s1']['overlap_frames']})"
    return (f" (contacts.jsonl begin row t {b['t']:g} s, impulse {b['impulse']:g}, separation {b['separation_m']:.3f} m; "
            f"eval_v4 S1: {d['eval_v4_s1']['impulse_contacts']} contacts with impulse > 0, "
            f"{d['eval_v4_s1']['overlap_frames']} overlap frames)")


def wp8_frozen_md(wp: Mapping) -> list[str]:
    """Section M: the frozen part of WP8 (counts and measured values; no interval, no test)."""
    reg, brake, bound, fail = wp["registration"], wp["brake_cal"], wp["boundary"], wp["controller_failures"]
    c, geometry, cc = wp["counts"], wp["start_geometry"], wp["boundary"]["collision_course"]
    errored = (
        "no launch errored" if c["no_verdict"] == 0
        else f"{c['no_verdict']} launch{'es' if c['no_verdict'] != 1 else ''} errored (no judgement)"
    )
    out = ["", "## M. WP8 frozen part: speed sweep with the built-in appearance time", "",
           f"WP8-sweep-v1 (sha256 {reg['registration_sha256']}) as applied by WP8-sweep-DEVIATIONS N1-N6, with N7 "
           f"and N8 (reading notes), through {reg['deviations_through']} (prefix sha256 {reg['deviations_sha256']}). {c['speed_launches']} sweep launches ({c['speeds']} speeds x "
           f"{c['seeds_per_speed']} seeds, seeds 11-55) and {c['brakecal_launches']} brake-calibration launches on the frozen "
           f"runtime (isarc27/v4-frozen {reg['tool_head'][:8]}), measured offline by Lane C's v4_wp8_measure.py "
           f"(sha256 {reg['tool_sha256']}); {errored}, {c['contacts']} with a car-pedestrian contact. Description only: "
           "no interval, no test. " + (
               f"Everything graded (grade distribution, v*_safe, its gap, UNSAFE lists) is pending {wp['pending']}"
               if wp["pending"] else
               f"Grades: {wp['grades_source']} (`{wp['grades_import']['file']}`, sha256 {wp['grades_import']['sha256']}); "
               "grade distribution, v*_safe, its gap and the UNSAFE lists follow WP8-sweep-v1 4.1 with N1")
           + "; no verify_v3 verdict is used.", "",
           f"t_lat = {brake['t_lat_s']} s, the controller's configured latency read from metrics.json of all "
           f"{brake['t_lat_launches_checked']} launches (N5); T_R = {wp['parameters']['t_r_s']} s, A = "
           f"{wp['parameters']['a_env_m_s2']} m/s2, D0 = {wp['parameters']['d0_m']} m from safety_params.json. "
           f"Pedestrian pace (measured) {wp['parameters']['v_walk_m_s']['min']:.4f} to "
           f"{wp['parameters']['v_walk_m_s']['max']:.4f} m/s.", "", "### M1. Brake calibration (dry)", ""]
    out.append(_md(
        ["v (m/s)", "a_max seeds 11 / 22 / 33", "Mean", "Mean - 6.1", "Mean - 6.2", "TTC_0 (s)", "TTC_0 - estimate (s)"],
        [[s["v_cmd"], _list(s["a_max_m_s2"]), f"{s['mean_m_s2']:.3f}", f"{s['mean_minus_6_1']:+.3f}",
          f"{s['mean_minus_6_2']:+.3f}", _list(s["ttc0_s"], 2), _list(s["ttc0_minus_estimate_s"], 2)]
         for s in brake["speeds"]],
    ))
    out += ["", f"{brake['dry_rule']}. a_max used per sweep speed (calibrated: the mean above; interpolated: linear between "
            "the neighbouring calibrated speeds):", ""]
    out.append(_md(
        ["v (m/s)", "a_max used (m/s2)", "Label", "From"],
        [[u["v_cmd"], f"{u['value']:.3f}", u["label"],
          "---" if u["from"] is None else f"{u['from'][0]} and {u['from'][1]} m/s"] for u in wp["a_max_used"]],
    ))
    out += ["", "### M2. Per speed: measured TTC_0 against the two lines and the conflict window", ""]
    out.append(_md(
        ["v", "TTC_phys", "TTC_env", "TTC_0, seeds 11 / 22 / 33 / 44 / 55", "Contacts", "First contact rel. speed",
         "Min centre dist. (m)", "TTC_0 >= phys", "TTC_0 >= env", "Window (s)", "Before / within / after (critical)",
         "Grades SAFE / MARGINAL / UNSAFE"],
        [[p["v_cmd"], f"{p['ttc_phys_s']:.3f}", f"{p['ttc_env_s']:.3f}", _list(p["ttc0_s"], 3), f"{p['contacts']}/{p['n']}",
          _list(p["first_contact_relative_speed_m_s"], 2) or "---",
          f"{p['min_centre_distance_m']['min']:.2f} to {p['min_centre_distance_m']['max']:.2f}",
          f"{p['side_phys']['above']}/{p['n']}", f"{p['side_env']['above']}/{p['n']}",
          f"{p['window_s'][0]:.3f} to {p['window_s'][1]:.3f}",
          f"{_segments(p['window_segments'])} ({p['window_segments']['critical']})",
          f"pending {wp['pending']}" if wp["pending"] else _dist_text(p["grade_distribution"])] for p in wp["per_speed"]],
    ))
    out += ["", "TTC_0 against the estimates (measured minus; s), and against N4's prediction written before the runs "
            f"({wp['n4']['source']}):", ""]
    out.append(_md(
        ["v", "- tool estimate (abs(x_ped)/1.4 + (5 - 2.1)/v), 5 seeds", "- (2.86 + 2.9/v)", "- (2.857 + 2.675/v)",
         "N4 predicted TTC_0", "Measured mean - N4", "N4 inside measured range", "a_max of the sweep's own runs (not used)"],
        [[p["v_cmd"], _list(p["ttc0_minus_estimate_s"], 2), _list(p["ttc0_minus_n1_formula_s"], 2),
          _list(p["ttc0_minus_n4_formula_s"], 2), f"{p['n4_ttc0_s']:.3f}", f"{p['ttc0_mean_minus_n4_s']:+.3f}",
          "yes" if wp["n4_check"]["ttc0_inside_measured_range"][str(p["v_cmd"])] else "no",
          f"{p['a_max_own_runs_m_s2']['mean']:.3f}"] for p in wp["per_speed"]],
    ))
    inside = wp["n4_check"]["ttc0_inside_measured_range"]
    out += ["", f"N4 as written before the runs: {wp['n4']['reading']}.", "", "Checked against the data:", "",
            f"- Every run above both lines: {'yes' if wp['n4_check']['every_run_above_env_and_phys'] else 'no'}.",
            f"- N4's predicted TTC_0 inside the measured range: {sum(inside.values())} of {len(inside)} speeds.",
            f"- {_sentence(wp['n4_check']['window']['text'])}",
            f"- {_sentence(wp['ttc0_excess']['text'])}", "",
            "### M3. Boundary along speed and failure gaps (N1)", ""]
    c_, w_, p_, e_ = bound["v_star_contact"], bound["v_star_contact_in_window"], bound["crossing_phys"], bound["crossing_env"]
    outside = cc["before"] + cc["after"]
    out.append(_md(["Quantity", "Value", "Flags"], [
        ["v*_contact (all runs)", c_["text"],
         f"non-monotone {c_['non_monotone']}; missing verdict {c_['missing_verdict']}; {outside} of {cc['runs']} runs are "
         f"outside the conflict window and do not test avoidance (below)"],
        ["v*_contact (within-window runs only)", w_["text"],
         f"same as all runs: {'yes' if w_['same_as_all_runs'] else 'no'}; speeds without a within-window run (vacuous): "
         f"{_join([str(v) for v in w_['vacuous_speeds']]) + ' m/s' if w_['vacuous_speeds'] else 'none'}"],
        ["v*_safe (every judged run SAFE or SAFE_MARGINAL, N1)",
         f"pending {wp['pending']}" if wp["pending"] else bound["v_star_safe"]["text"],
         "---" if wp["pending"] else f"non-monotone {bound['v_star_safe']['non_monotone']}; missing verdict "
         f"{bound['v_star_safe']['missing_verdict']}; grades: eval_v4 v1.1 (hazard arm)"],
        ["Speed step where measured TTC_0 meets TTC_phys", p_["text_crossing"],
         f"non-monotone {p_['non_monotone']}; speeds with runs on both sides {bound['straddle_speeds']['phys'] or 'none'}"],
        ["Speed step where measured TTC_0 meets TTC_env", e_["text_crossing"],
         f"non-monotone {e_['non_monotone']}; speeds with runs on both sides {bound['straddle_speeds']['env'] or 'none'}"],
        ["Failure gap, contact (v*_contact minus the TTC_phys step)", _gap_text(bound["gap_contact"]), "---"],
        ["Failure gap, safe (v*_safe minus the TTC_env step)",
         f"pending {wp['pending']}" if wp["pending"] else _gap_text(bound["gap_safe"]), "---"],
    ]))
    out += ["", cc["text"], "", bound["reading"]]
    cf, un = fail["controller_failures"], fail["physically_unavoidable"]
    seg = fail["runs_by_segment"]
    split = geometry["split"]
    out += ["", "### M4. Controller failures (section 4.3), dry", "",
            f"Conflict window per run (N2, measured pace): runs before / within / after / critical = {seg['before']} / "
            f"{seg['within']} / {seg['after']} / {seg['critical']} of {fail['runs']}.", ""]
    out.append(_md(["List", "Runs", "Before / within / after (critical)"], [
        ["Contact with TTC_0 >= TTC_phys (controller failure)", cf["n"],
         f"{_segments(cf['by_segment'])} ({cf['by_segment']['critical']})"],
        ["Contact with TTC_0 < TTC_phys (physically unavoidable)", un["n"],
         f"{_segments(un['by_segment'])} ({un['by_segment']['critical']})"],
        ["UNSAFE without contact, TTC_0 >= TTC_phys (controller failure)"] + (
            [f"pending {wp['pending']}", "---"] if wp["pending"] else
            [fail["unsafe_without_contact"]["n"], f"{_segments(fail['unsafe_without_contact']['by_segment'])} "
             f"({fail['unsafe_without_contact']['by_segment']['critical']})"]),
    ]))
    out += ["", "Start geometry and the window. " + _sentence(next(n["text"] for n in wp["notes"] if n["id"] == "start_geometry")),
            "", "All 40 runs by the window, the registered split first (before / within / after; after per speed):", ""]
    out.append(_md(["Split", "Before / within / after", "After, per speed"], [
        [geometry["split_notes"][k], _segments(split[k]),
         ", ".join(f"{v} m/s {split[k]['by_speed'][str(v)]['after']}" for v in SPEEDS)]
        for k in ("registered", "measured_start_xz", "measured_start_xz_and_z")
    ]))
    if not wp["pending"]:
        g = wp["grade_outputs"]
        xc = g["s1_crosscheck"]
        uw = fail["unsafe_without_contact"]["rows"]
        out += ["", f"### M4b. Grades ({wp['grades_source']})", "",
                f"Sweep runs SAFE / SAFE_MARGINAL / UNSAFE: {_dist_text(g['grade_distribution'])} of "
                f"{c['speed_launches']}. Brake calibration (recorded, enters no grade-based output): "
                f"{_dist_text(g['brakecal_grade_distribution'])} of {c['brakecal_launches']}.", ""]
        out.append(_md(["List", "Runs"], [
            ["UNSAFE (sweep)", _run_list(g["unsafe_list"])],
            ["UNSAFE without contact, TTC_0 >= TTC_phys", _run_list([{**r, "set": "speed"} for r in uw])],
            ["For PM: graded outside SAFE / SAFE_MARGINAL / UNSAFE (no verdict)", _run_list(g["no_verdict_runs"])],
            ["For PM: measured contact, eval_v4 S1 passes", _run_list(xc["measured_contact_eval_s1_pass"])],
            ["For PM: no measured contact, eval_v4 S1 fails", _run_list(xc["no_measured_contact_eval_s1_fail"])],
        ] + ([["For PM: grade_existing.py against eval_v4 (hazard rows; list in R″2)",
               f"{ge['n_compared']} compared; grade differs {ge['n_grade_differs']}, a rule differs in "
               f"{ge['n_runs_differing']}"]] if (ge := g.get("grade_existing_crosscheck")) else [])))
        out += ["", f"The S1 lists compare {xc['n_compared']} runs (sweep and brake calibration); the contact-based "
                "outputs above keep the measured contact (Lane C's tool), nothing is reselected."]
    out += ["", "### M5. Notes", ""]
    out += [f"- {_sentence(n['text'])}" for n in wp["notes"] if n["id"] != "start_geometry"]
    out += ["", "Sources (sha256):", ""]
    out += [f"- `data/{DATA_DIR}/{name}`: {sha}" for name, sha in wp["sources"].items()]
    if wp.get("grades_import"):
        out.append(f"- `{wp['grades_import']['file']}`: {wp['grades_import']['sha256']}")
    return out


# ---------- figures ----------

INK: Final = "#222222"
MUTED: Final = "#666666"
GRID: Final = "#dddddd"
BLUE: Final = "#0072B2"  # no contact
VERMILION: Final = "#D55E00"  # contact
GREEN: Final = "#009E73"  # TTC_phys
PURPLE: Final = "#CC79A7"  # TTC_env
GOLD: Final = "#8A6D00"  # 2.86 + 2.9/v
BAND: Final = "#fdebd3"
GRADE_FILL: Final = {"SAFE": "#56B4E9", "SAFE_MARGINAL": "#E69F00", "UNSAFE": "#7570B3"}  # figure 2's grade colours
NO_GRADE_FILL: Final = "#bbbbbb"


def _n(x: float) -> str:
    return f"{x:.2f}"


class _Svg:
    """A minimal deterministic SVG writer (standard library only): numbers are written with two decimals."""

    def __init__(self, width: int, height: int, title: str, desc: str) -> None:
        self.width, self.height = width, height
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            'font-family="Helvetica, Arial, sans-serif" role="img">',
            f"<title>{escape(title)}</title>",
            f"<desc>{escape(desc)}</desc>",
            f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        ]

    def line(self, x1, y1, x2, y2, stroke=INK, width=1.0, dash=None) -> None:
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<line x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" stroke="{stroke}" stroke-width="{_n(width)}"{extra}/>'
        )

    def rect(self, x, y, w, h, fill, stroke="none", opacity=1.0) -> None:
        self.parts.append(
            f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" fill="{fill}" stroke="{stroke}" '
            f'fill-opacity="{_n(opacity)}"/>'
        )

    def circle(self, x, y, r, fill, stroke, dash=None) -> None:
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        self.parts.append(
            f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}" fill="{fill}" stroke="{stroke}" stroke-width="1.50"{extra}/>'
        )

    def cross(self, x, y, half, stroke) -> None:
        self.line(x - half, y - half, x + half, y + half, stroke, 2.0)
        self.line(x - half, y + half, x + half, y - half, stroke, 2.0)

    def square(self, x, y, half, fill, stroke) -> None:
        self.parts.append(
            f'<rect x="{_n(x - half)}" y="{_n(y - half)}" width="{_n(2 * half)}" height="{_n(2 * half)}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="1.50"/>'
        )

    def polyline(self, points: Sequence[tuple[float, float]], stroke, width=2.0, dash=None) -> None:
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        pts = " ".join(f"{_n(x)},{_n(y)}" for x, y in points)
        self.parts.append(f'<polyline points="{pts}" fill="none" stroke="{stroke}" stroke-width="{_n(width)}"{extra}/>')

    def text(self, x, y, s, size=12, anchor="start", fill=INK, weight="normal", rotate=None, italic=False) -> None:
        turn = f' transform="rotate({rotate} {_n(x)} {_n(y)})"' if rotate else ""
        style = ' font-style="italic"' if italic else ""
        self.parts.append(
            f'<text x="{_n(x)}" y="{_n(y)}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
            f'font-weight="{weight}"{style}{turn}>{escape(s)}</text>'
        )

    def render(self) -> str:
        return "\n".join([*self.parts, "</svg>"]) + "\n"


class _Axes:
    """A linear x axis (speed) and y axis in a rectangle of the figure."""

    def __init__(self, svg: _Svg, left, top, right, bottom, x_range, y_range) -> None:
        self.svg, self.l, self.t, self.r, self.b = svg, left, top, right, bottom
        self.x0, self.x1 = x_range
        self.y0, self.y1 = y_range

    def x(self, v: float) -> float:
        return self.l + (v - self.x0) / (self.x1 - self.x0) * (self.r - self.l)

    def y(self, v: float) -> float:
        return self.b - (v - self.y0) / (self.y1 - self.y0) * (self.b - self.t)

    def frame(self, x_ticks: Sequence[float], y_ticks: Sequence[float], x_label: str, y_label: str | None) -> None:
        s = self.svg
        for t in y_ticks:
            s.line(self.l, self.y(t), self.r, self.y(t), GRID, 1.0)
            s.text(self.l - 8, self.y(t) + 4, f"{t:g}", 11, "end", MUTED)
        for t in x_ticks:
            s.line(self.x(t), self.b, self.x(t), self.b + 5, INK, 1.0)
            s.text(self.x(t), self.b + 19, f"{t:g}", 11, "middle", MUTED)
        s.line(self.l, self.b, self.r, self.b, INK, 1.2)
        s.line(self.l, self.t, self.l, self.b, INK, 1.2)
        s.text((self.l + self.r) / 2, self.b + 38, x_label, 12, "middle")
        if y_label:
            s.text(self.l - 46, (self.t + self.b) / 2, y_label, 12, "middle", rotate=-90)


def _jitter(seed: int) -> float:
    """-0.5 .. +0.5 in fifths for the five seeds, so that the seeds of one speed do not overlap."""
    return (SEEDS.index(seed) - 2) / 4


def _marker(svg: _Svg, x: float, y: float, contact: bool, outside: bool = False) -> None:
    """Filled: a contact.  Open: no contact, solid inside the conflict window, dotted outside it (not on a collision
    course)."""
    if contact:
        svg.circle(x, y, 5.0, VERMILION, VERMILION)
    elif outside:
        svg.circle(x, y, 5.0, "#ffffff", BLUE, "1.5 2")
    else:
        svg.circle(x, y, 5.0, "#ffffff", BLUE)


def _legend(svg: _Svg, x: float, y: float, no_verdict: int) -> None:
    """The markers of a run, one per row, and the cross for a launch without a judgement (N1 reserves the open marker
    for it; here an open circle is no contact)."""
    rows = (
        (False, False, "open circle: no contact, inside the conflict window"),
        (False, True, "dotted circle: no contact, outside the conflict window (not on a collision course)"),
        (True, False, "filled circle: contact"),
    )
    for i, (contact, outside, label) in enumerate(rows):
        _marker(svg, x, y + 16 * i, contact, outside)
        svg.text(x + 12, y + 16 * i + 4, label, 11, "start", INK)
    svg.cross(x, y + 48, 4.0, INK)
    svg.text(x + 12, y + 52, f"cross: launch without a judgement (errored): {no_verdict} runs", 11, "start", INK)


def _outside_text(per: Sequence[Mapping]) -> str:
    parts = [f"{p['v_cmd']} m/s {p['window_segments']['before'] + p['window_segments']['after']}/{p['n']}"
             for p in per if p["window_segments"]["before"] + p["window_segments"]["after"]]
    return ", ".join(parts)


def _edge_band(svg: _Svg, ax: "_Axes", b: Mapping, name: str, y_text: float, fill: str | None, dash: str | None,
               all_text: str) -> None:
    """A boundary along speed: a band over its interval, or a bar at the edge of the tested range."""
    if b["interval"] is not None:
        x0, x1 = ax.x(b["interval"][0]), ax.x(b["interval"][1])
        if fill:
            svg.rect(x0, ax.t, x1 - x0, ax.b - ax.t, fill, opacity=1.0)
        else:
            for x in (x0, x1):
                svg.line(x, ax.t, x, ax.b, INK, 1.5, dash)
        svg.text((x0 + x1) / 2, y_text, f"{name} {b['text']}", 11, "middle", INK)
    elif b["edge"] == "all_hold":
        svg.line(ax.x(10), y_text - 4, ax.r, y_text - 4, INK, 2.0, dash)
        svg.text(ax.x(10) - 8, y_text, f"{name} {b['text']}: {all_text}", 11, "end", INK)
    else:
        svg.line(ax.l, y_text - 4, ax.x(3), y_text - 4, INK, 2.0, dash)
        svg.text(ax.x(3) + 8, y_text, f"{name} {b['text']}", 11, "start", INK)


def _wrap_px(text: str, size: float, width: float) -> list[str]:
    """``text`` broken into lines that fit ``width`` user units at font ``size`` (``analysis.svg.CHAR_EM`` per
    character, as the WP8-v2 captions)."""
    return textwrap.wrap(text, width=max(20, int(width / (size * CHAR_EM))), break_long_words=False)


def strip_svg(wp: Mapping) -> str:
    """Figure 1 (N1): one point per run over speed, filled for a contact, open for none (dotted outside the conflict
    window), N in the corner; with the grades, one row per grade (SAFE, SAFE_MARGINAL, UNSAFE; a "no grade" row only
    when a run has none) and v*_safe drawn beside v*_contact; without them the grade rows and v*_safe are pending.
    v*_contact is a band (or a bar at the edge of the tested range) and the annotation says which runs are not on a
    collision course."""
    runs, bound, per = wp["runs"], wp["boundary"]["v_star_contact"], wp["per_speed"]
    graded = not wp["pending"]
    n_contact = sum(r["contact"] for r in runs)
    outside = sum(p["window_segments"]["before"] + p["window_segments"]["after"] for p in per)
    outside_text = _outside_text(per)
    rows = list(GRADES) + (["no grade"] if graded and any(not judged(r["grade"]) for r in runs) else [])
    left = 110 if graded else 70
    note = _wrap_px(f"{outside} of {len(runs)} runs are outside the conflict window, not on a collision course: "
                    f"{outside_text}", 11, 690 - left - 8) if outside else []
    caption = _wrap_px(f"Rows: eval_v4 grade, {wp['grades_source']}; v*_safe dashed (every judged run SAFE or "
                       "SAFE_MARGINAL, N1)", 10, 720 - left - 16) if graded else []
    extra = 13 * max(0, len(note) - 1) + 13 * max(0, len(caption) - 1)
    height = 350 + (90 + 30 * (len(rows) - 3) if graded else 0) + extra
    safe = wp["boundary"]["v_star_safe"]
    svg = _Svg(720, height, "WP8 frozen part: runs over speed", (
        f"{len(runs)} launches, one point per run over the commanded speed 3 to 10 m/s, five seeds per speed; filled: "
        f"car-pedestrian contact ({n_contact} runs), open: none (dotted: outside the conflict window). v*_contact "
        f"{bound['text']}"
        + (f"; {outside} runs are outside the conflict window ({outside_text}) and do not test avoidance" if outside else "")
        + (f". Rows: eval_v4 grade ({wp['grades_source']}); v*_safe {safe['text']}." if graded
           else f". Grades pending {wp['pending']}.")))
    bottom = 214 + (height - 350) - 13 * max(0, len(caption) - 1)
    ax = _Axes(svg, left, 62, 690, bottom, (2.5, 10.5), (0, 1))
    svg.text(70, 22, "Runs over commanded speed (frozen runtime, built-in appearance time)", 14, "start", INK, "bold")
    svg.text(690, 42, f"N = {len(runs)}   contact = {n_contact}   no verdict = {wp['counts']['no_verdict']}", 12, "end", INK)
    _edge_band(svg, ax, bound, "v*_contact", ax.t + 16, BAND, None, "no contact at any tested speed")
    if graded:
        _edge_band(svg, ax, safe, "v*_safe", ax.t + 32, None, "5 3", "no UNSAFE at any tested speed")
    for k, line in enumerate(note):
        svg.text(ax.l + 8, ax.t + (48 if graded else 34) + 13 * k, line, 11, "start", INK)
    ax.frame(list(SPEEDS), [], "Commanded speed v_cmd (m/s)", None)
    if graded:
        top = ax.t + 60 + 13 * max(0, len(note) - 1)
        step = (ax.b - top) / len(rows)
        for i, label in enumerate(rows):
            mid = top + step * (i + 0.5)
            svg.line(ax.l, mid, ax.r, mid, GRID, 1.0)
            svg.text(ax.l - 8, mid + 4, label, 11, "end", MUTED)
            for r in runs:
                if (r["grade"] if judged(r["grade"]) else "no grade") == label:
                    _marker(svg, ax.x(r["v_cmd"]), mid + _jitter(r["seed"]) * min(40.0, step - 14),
                            r["contact"], r["segment"] != "within")
        for k, line in enumerate(caption):
            svg.text(ax.l, ax.b + 54 + 13 * k, line, 10, "start", MUTED, italic=True)
    else:
        mid = (ax.t + ax.b) / 2 + 16
        svg.line(ax.l, mid, ax.r, mid, GRID, 1.0)
        for r in runs:
            _marker(svg, ax.x(r["v_cmd"]), mid + _jitter(r["seed"]) * 44, r["contact"], r["segment"] != "within")
        svg.text(ax.l - 8, mid + 4, "all runs", 11, "end", MUTED)
        svg.text(ax.l, ax.b + 54, f"Grade rows, v*_safe and the grade colours: pending {wp['pending']}", 11, "start", MUTED, italic=True)
    shift = 13 * max(0, len(caption) - 1)
    _legend(svg, ax.l, ax.b + 74 + shift, wp["counts"]["no_verdict"])
    svg.text(ax.r, ax.b + 78 + shift, "five seeds (11-55) stacked at each speed", 11, "end", MUTED)
    return svg.render()


def ttc0_svg(wp: Mapping) -> str:
    """Figure 2 (N1): measured TTC_0 per run over speed with the curves TTC_phys(v), TTC_env(v) and 2.86 + 2.9/v, and
    the upper end of the conflict window (N2): a run above it is not on a collision course."""
    runs, per, par = wp["runs"], wp["per_speed"], wp["parameters"]
    calibrated = {float(s["v_cmd"]): s["mean_m_s2"] for s in wp["brake_cal"]["speeds"]}
    svg = _Svg(720, 480 if wp["pending"] else 504, "WP8 frozen part: measured TTC_0 over speed", (
        f"Measured TTC_0 of {len(runs)} runs over the commanded speed with the curves TTC_phys(v) (t_lat {par['t_lat_s']} s, "
        "calibrated a_max, interpolated between 3, 5, 7, 10 m/s), TTC_env(v), 2.86 + 2.9/v and the upper end of the "
        "conflict window (N2)." + (f" Points coloured by eval_v4 grade ({wp['grades_source']}), a cross for a contact."
                                   if not wp["pending"] else "")))
    ax = _Axes(svg, 70, 62, 600, 330, (2.5, 10.5), (0, 5))
    svg.text(70, 22, "Measured TTC_0 against the physical and design lines", 14, "start", INK, "bold")
    svg.text(690, 42, f"N = {len(runs)}   contact = {sum(r['contact'] for r in runs)}", 12, "end", INK)
    ax.frame(list(SPEEDS), [0, 1, 2, 3, 4, 5], "Commanded speed v_cmd (m/s)", "TTC_0 (s)")
    grid = [3 + 0.25 * i for i in range(29)]
    phys = [(ax.x(v), ax.y(ttc_phys(v, interpolate(v, calibrated)[0], par["t_lat_s"], par["d0_m"]))) for v in grid]
    env = [(ax.x(v), ax.y(ttc_env(v, par["t_r_s"], par["a_env_m_s2"], par["d0_m"]))) for v in grid]
    n1 = [(ax.x(v), ax.y(N1_FORMULA[0] + N1_FORMULA[1] / v)) for v in grid]
    ends = [(ax.x(p["v_cmd"]), ax.y(p["window_s"][1])) for p in per]
    svg.polyline(phys, GREEN, 2.5)
    svg.polyline(env, PURPLE, 2.5)
    svg.polyline(n1, GOLD, 2.0, "6 4")
    svg.polyline(ends, INK, 1.5, "2 3")
    for p in per:
        y = ax.y(p["ttc_phys_s"])
        if p["a_max_label"] == "calibrated":
            svg.square(ax.x(p["v_cmd"]), y, 3.5, GREEN, GREEN)
        else:
            svg.square(ax.x(p["v_cmd"]), y, 3.5, "#ffffff", GREEN)
    graded = not wp["pending"]
    for r in runs:
        x, y = ax.x(r["v_cmd"] + 0.35 * _jitter(r["seed"])), ax.y(r["ttc0_s"])
        if graded:  # N1: coloured by grade, a contact marked
            svg.circle(x, y, 5.0, GRADE_FILL.get(r["grade"], NO_GRADE_FILL), INK,
                       "1.5 2" if r["segment"] != "within" else None)
            if r["contact"]:
                svg.cross(x, y, 4.0, INK)
        else:
            _marker(svg, x, y, r["contact"], r["segment"] != "within")
    for label, points, colour in (
        ("2.86 + 2.9/v", n1, GOLD), ("TTC_env(v)", env, PURPLE), ("TTC_phys(v)", phys, GREEN),
        ("window end (N2)", ends, INK),
    ):
        y = points[-1][1]
        svg.line(points[-1][0] + 3, y, ax.r + 4, y, colour, 1.0, "2 3")
        svg.text(ax.r + 8, y + 4, label, 11, "start", colour, "bold")
    svg.text(ax.l, ax.b + 54, f"t_lat {par['t_lat_s']} s (controller configuration); T_R {par['t_r_s']:g} s, A {par['a_env_m_s2']:g} m/s2, "
             f"D0 {par['d0_m']:g} m", 10, "start", MUTED)
    svg.text(ax.l, ax.b + 68, "a_max: calibrated mean at 3, 5, 7, 10 m/s (filled squares), linear interpolation between them (open squares)",
             10, "start", MUTED)
    if graded:
        x0, y0 = ax.l, ax.b + 88
        for i, g in enumerate(GRADES):
            svg.circle(x0 + 150 * i, y0, 5.0, GRADE_FILL[g], INK)
            svg.text(x0 + 150 * i + 12, y0 + 4, g, 11, "start", INK)
        svg.circle(x0, y0 + 16, 5.0, "#ffffff", INK, "1.5 2")
        svg.text(x0 + 12, y0 + 20, "dotted outline: outside the conflict window", 11, "start", INK)
        svg.cross(x0, y0 + 32, 4.0, INK)
        svg.text(x0 + 12, y0 + 36, f"cross: car-pedestrian contact; errored launches (no judgement): "
                 f"{wp['counts']['no_verdict']}", 11, "start", INK)
        for k, line in enumerate(_wrap_px(f"grades: {wp['grades_source']}", 9, 690 - ax.l)):
            svg.text(ax.l, ax.b + 144 + 12 * k, line, 9, "start", MUTED, italic=True)
    else:
        _legend(svg, ax.l, ax.b + 88, wp["counts"]["no_verdict"])
        svg.text(690, ax.b + 92, f"grades pending {wp['pending']}", 11, "end", MUTED, italic=True)
    return svg.render()


def wp8_figures(wp: Mapping) -> dict[str, str]:
    """Figure path (relative to the repository root) -> SVG text."""
    return {f"{FIGURE_DIR}/strip_speed.svg": strip_svg(wp), f"{FIGURE_DIR}/ttc0_speed.svg": ttc0_svg(wp)}

