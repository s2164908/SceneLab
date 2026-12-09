import hashlib
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from analysis import wp8
from analysis.wp8 import (
    CAL_SPEEDS,
    PENDING_TEXT,
    SEEDS,
    SPEEDS,
    Wp8Error,
    boundary_along_speed,
    conflict_window,
    crossing_text,
    interpolate,
    side_of,
    speed_gap,
    ttc_env,
    ttc_phys,
    window_measured_geometry,
    window_segment,
    wp8_figures,
    wp8_frozen_computed,
    wp8_frozen_md,
    wp8_frozen_summary,
)

REPO = Path(__file__).resolve().parent.parent
GEOMETRY = {"ped_start_x_m": -4.0, "ped_start_z_m": 50.0, "car_x_at_ped_start_m": 0.0}
PARAMS = {"vehicle_pedestrian": {"reaction_time_s": 1.0, "decel_m_s2": 3.4, "margin_m": 2.0}}


# ---------- formulas against the numbers WP8-sweep-DEVIATIONS N4 wrote before any run ----------


def test_ttc_env_is_n4s_row():
    assert [round(ttc_env(v, 1.0, 3.4, 2.0), 3) for v in SPEEDS] == [
        2.108, 2.088, 2.135, 2.216, 2.315, 2.426, 2.546, 2.671]


def test_ttc_phys_at_the_nominal_values_is_n4s_row():
    assert [round(ttc_phys(v, 6.1, 0.05, 2.0), 3) for v in SPEEDS] == [
        0.963, 0.878, 0.860, 0.875, 0.909, 0.956, 1.010, 1.070]


def test_conflict_window_at_the_nominal_pace_is_n2s_table():
    lower = [round(conflict_window(v, 1.36)[0], 3) for v in SPEEDS]
    assert lower == [0.564, 0.951, 1.184, 1.339, 1.450, 1.533, 1.597, 1.649]
    assert {round(conflict_window(v, 1.36)[1], 3) for v in SPEEDS} == {3.768}


def test_conflict_window_follows_the_measured_pace():
    lower, upper = conflict_window(10, 1.355855)
    assert upper == pytest.approx(5.125 / 1.355855) and lower == pytest.approx(2.875 / 1.355855 - 0.465)
    assert conflict_window(10, 1.5)[1] < upper  # a faster pedestrian is out of the way sooner


@pytest.mark.parametrize(
    ("ttc0", "segment", "critical"),
    [
        (0.5, "before", False),
        (1.0, "before", True),  # 0.03 under the lower end 1.03
        (1.03, "within", True),
        (2.0, "within", False),
        (3.78, "within", True),
        (3.80, "after", True),  # within 0.04 of the upper end 3.78
        (3.9, "after", False),
    ],
)
def test_window_segment_and_critical(ttc0, segment, critical):
    assert window_segment(ttc0, 1.03, 3.78) == (segment, critical)


def test_side_of_a_line_counts_equal_as_above():
    assert side_of(1.0, 1.0) == "above" and side_of(0.999, 1.0) == "below" and side_of(2.0, 1.0) == "above"


# ---------- interpolation (N6) ----------

CAL = {3.0: 6.0, 5.0: 6.4, 7.0: 6.2, 10.0: 5.9}


def test_interpolate_returns_a_calibrated_value_itself():
    assert interpolate(5.0, CAL) == (6.4, "calibrated", None)


@pytest.mark.parametrize(
    ("v", "value", "neighbours"),
    [(4.0, 6.2, (3.0, 5.0)), (6.0, 6.3, (5.0, 7.0)), (8.0, 6.1, (7.0, 10.0)), (9.0, 6.0, (7.0, 10.0))],
)
def test_interpolate_is_linear_between_the_neighbouring_calibrated_speeds(v, value, neighbours):
    got, label, between = interpolate(v, CAL)
    assert got == pytest.approx(value) and label == "interpolated" and between == neighbours


@pytest.mark.parametrize("v", [2.9, 10.5])
def test_interpolate_does_not_extrapolate(v):
    with pytest.raises(Wp8Error, match="no extrapolation"):
        interpolate(v, CAL)


# ---------- boundary along speed (N1) ----------


def _states(oks, missing=()):
    return [{"v": float(v), "ok": ok, "no_verdict": int(v in missing)} for v, ok in zip(SPEEDS, oks, strict=True)]


def test_boundary_all_hold_is_at_or_above_the_top_speed():
    b = boundary_along_speed(_states([True] * 8))
    assert (b["text"], b["edge"], b["interval"], b["v_star"]) == (">= 10 m/s", "all_hold", None, 10.0)
    assert not b["non_monotone"] and not b["missing_verdict"]


def test_boundary_none_hold_is_below_the_lowest_speed():
    b = boundary_along_speed(_states([False] * 8))
    assert (b["text"], b["edge"], b["interval"], b["v_star"]) == ("< 3 m/s", "below_lowest", None, None)


def test_boundary_is_the_interval_from_the_last_speed_that_holds_to_the_next():
    b = boundary_along_speed(_states([True, True, True, False, False, False, False, False]))
    assert (b["text"], b["interval"], b["v_star"], b["edge"]) == ("[5, 6] m/s", [5.0, 6.0], 5.0, None)
    assert not b["non_monotone"]


def test_boundary_non_monotone_takes_the_first_failing_speed_and_flags_it():
    b = boundary_along_speed(_states([True, True, False, True, True, False, True, True]))
    assert (b["text"], b["non_monotone"]) == ("[4, 5] m/s", True)
    assert [s["ok"] for s in b["per_speed"]] == [True, True, False, True, True, False, True, True]  # every step listed


def test_boundary_a_lone_failure_at_the_lowest_speed_is_below_the_range_and_non_monotone():
    b = boundary_along_speed(_states([False] + [True] * 7))
    assert (b["text"], b["non_monotone"]) == ("< 3 m/s", True)


def test_boundary_flags_a_missing_verdict_at_the_flip_only():
    flip = _states([True, True, False, False, False, False, False, False], missing={4})
    assert boundary_along_speed(flip)["missing_verdict"]  # the flip is between 4 and 5 m/s: 4 m/s is one of them
    elsewhere = _states([True, True, False, False, False, False, False, False], missing={9})
    assert not boundary_along_speed(elsewhere)["missing_verdict"]
    nobody = _states([True, None, False, False, False, False, False, False])
    assert boundary_along_speed(nobody)["missing_verdict"] and boundary_along_speed(nobody)["text"] == "[3, 4] m/s"


@pytest.mark.parametrize("speeds", [[], [4.0, 3.0], [3.0, 3.0]])
def test_boundary_needs_ascending_distinct_speeds(speeds):
    with pytest.raises(Wp8Error):
        boundary_along_speed([{"v": v, "ok": True} for v in speeds])


def test_crossing_text_never_extrapolates():
    all_hold = boundary_along_speed(_states([True] * 8))
    assert crossing_text(all_hold) == "> 10 m/s, not within the tested range"
    assert crossing_text(boundary_along_speed(_states([False] * 8))) == "< 3 m/s"
    assert crossing_text(boundary_along_speed(_states([True] * 3 + [False] * 5))) == "[5, 6] m/s"


def test_speed_gap_is_the_interval_of_differences():
    contact = boundary_along_speed(_states([True] * 6 + [False] * 2))  # [8, 9]
    crossing = boundary_along_speed(_states([True] * 3 + [False] * 5))  # [5, 6]
    assert speed_gap(contact, crossing) == {"status": "interval", "min": 2.0, "max": 4.0, "reason": None}


def test_speed_gap_without_two_intervals_is_not_determined():
    contact = boundary_along_speed(_states([True] * 8))
    crossing = boundary_along_speed(_states([True] * 8))
    gap = speed_gap(contact, crossing)
    assert gap["status"] == "not_determined" and gap["min"] is None and "not within the tested range" in gap["reason"]


# ---------- the analysis from synthetic launches ----------


def _launch(v, seed, ttc0, *, contact=False, speed=None, a_max=6.0, v_walk=1.36, latency=0.05, ped_x=-4.0, car_x=0.0,
            ped_z=50.0):
    return {
        "item_id": f"wp8-sweep-v{v:02d}", "seed": seed, "launch": 1, "v_cmd_m_s": float(v), "status": "measured",
        "evidence": f"/cold/{v}/{seed}", "ttc0_s": ttc0, "ttc0_estimate_s": ttc0 - 0.3, "a_max_m_s2": a_max,
        "min_centre_distance_m": 5.0 if not contact else 0.4, "contact": contact, "contact_first_t_s": 9.0 if contact else None,
        "contact_relative_speed_m_s": speed if contact else None, "latency_s": latency, "v_walk_m_s": v_walk,
        "path_z_m": 50.0, "ped_start_x_m": ped_x, "ped_start_z_m": ped_z, "car_x_at_ped_start_m": car_x,
    }


def _synthetic(overrides=None, **kwargs):
    """Brake calibration a_max 6.0 (v 3), 6.2, 6.4, 6.6 (v 10); every sweep run at TTC_0 = 3.5 unless overridden."""
    cal = {v: [{**_launch(v, s, 4.0, a_max=a), "evidence": f"/cold/cal/{v}/{s}"} for s in (11, 22, 33)]
           for v, a in zip(CAL_SPEEDS, (6.0, 6.2, 6.4, 6.6), strict=True)}
    runs = {(v, s): _launch(v, s, 3.5) for v in SPEEDS for s in SEEDS}
    runs.update(overrides or {})
    sweep = {v: [runs[(v, s)] for s in SEEDS] for v in SPEEDS}
    return wp8_frozen_computed(cal, sweep, PARAMS, 52, **kwargs)


def test_synthetic_without_contact():
    wp = _synthetic()
    assert wp["counts"] == {"brakecal_launches": 12, "speed_launches": 40, "speeds": 8, "seeds_per_speed": 5,
                            "no_verdict": 0, "contacts": 0}
    used = {u["v_cmd"]: (u["value"], u["label"]) for u in wp["a_max_used"]}
    assert used[3] == (6.0, "calibrated") and used[4] == (6.1, "interpolated") and used[6] == (6.3, "interpolated")
    assert used[8][1] == "interpolated" and used[8][0] == pytest.approx(6.4 + (6.6 - 6.4) / 3, abs=1e-6)
    bound = wp["boundary"]
    assert bound["v_star_contact"]["text"] == ">= 10 m/s" and bound["crossing_phys"]["text_crossing"].startswith("> 10 m/s")
    assert bound["gap_contact"]["status"] == "not_determined"
    assert wp["controller_failures"]["controller_failures"]["n"] == 0
    per = {p["v_cmd"]: p for p in wp["per_speed"]}
    assert per[4]["ttc_phys_s"] == round(ttc_phys(4, 6.1, 0.05, 2.0), 6) and per[4]["side_phys"] == {"above": 5, "below": 0}


def test_synthetic_contacts_are_split_by_the_physical_line_and_the_window():
    # v 6: TTC_phys 0.877, TTC_env 2.216, window (v_walk 1.36) 1.339 .. 3.768
    over = {
        (6, 11): _launch(6, 11, 3.5, contact=True, speed=2.5),  # above phys, within the window: controller failure
        (6, 22): _launch(6, 22, 0.5, contact=True, speed=4.0),  # below phys, before the window: unavoidable
        (6, 33): _launch(6, 33, 3.9, contact=True, speed=1.0),  # above phys, after the window
        (6, 44): _launch(6, 44, 3.76, contact=True, speed=1.5),  # within, critical (0.008 under the upper end)
    }
    wp = _synthetic(over)
    fail, unavoidable = wp["controller_failures"]["controller_failures"], wp["controller_failures"]["physically_unavoidable"]
    assert (fail["n"], unavoidable["n"]) == (3, 1)
    assert fail["by_segment"] == {"before": 0, "within": 2, "after": 1, "critical": 1}  # only 3.76 is near an end
    assert unavoidable["by_segment"] == {"before": 1, "within": 0, "after": 0, "critical": 0}
    assert unavoidable["rows"][0]["contact_relative_speed_m_s"] == 4.0 and unavoidable["rows"][0]["seed"] == 22
    assert [r["seed"] for r in fail["rows"]] == [11, 33, 44]
    assert all(r["grade"] == {"value": None, "pending": PENDING_TEXT} for r in fail["rows"])
    per = {p["v_cmd"]: p for p in wp["per_speed"]}
    assert per[6]["contacts"] == 4 and per[6]["first_contact_relative_speed_m_s"] == [2.5, 4.0, 1.0, 1.5]
    assert per[6]["side_phys"] == {"above": 4, "below": 1}
    # contact at 6 m/s, none at 3-5: v*_contact is [5, 6]
    assert wp["boundary"]["v_star_contact"]["text"] == "[5, 6] m/s"
    assert wp["counts"]["contacts"] == 4


def test_synthetic_crossing_inside_the_range_gives_a_gap_interval():
    # TTC_0 under TTC_phys from 8 m/s up (about 0.96): runs at 0.5 s; contact from 6 m/s up
    over = {(v, s): _launch(v, s, 0.5, contact=(v >= 6), speed=3.0) for v in (8, 9, 10) for s in SEEDS}
    over |= {(v, s): _launch(v, s, 3.5, contact=True, speed=2.0) for v in (6, 7) for s in SEEDS}
    wp = _synthetic(over)
    bound = wp["boundary"]
    assert bound["crossing_phys"]["text"] == "[7, 8] m/s" and bound["v_star_contact"]["text"] == "[5, 6] m/s"
    assert bound["gap_contact"] == {**bound["gap_contact"], "status": "interval", "min": -3.0, "max": -1.0}
    assert bound["crossing_env"]["text"] == "[7, 8] m/s"  # TTC_env(7) 2.315 < 3.5, TTC_env(8) 2.426 > 0.5


def test_synthetic_a_run_on_both_sides_of_a_line_is_listed():
    wp = _synthetic({(7, 33): _launch(7, 33, 0.4)})  # TTC_phys(7) = 0.911: one of five below
    assert wp["boundary"]["straddle_speeds"]["phys"] == [7]
    assert wp["boundary"]["crossing_phys"]["text"] == "[6, 7] m/s"


def test_every_grade_based_output_is_null_and_pending():
    wp = _synthetic()
    pending = {"value": None, "pending": "eval_v4 v1.0 (11/15)"}
    assert PENDING_TEXT == "eval_v4 v1.0 (11/15)"
    assert wp["boundary"]["v_star_safe"] == pending and wp["boundary"]["gap_safe"]["value"] is None
    assert wp["controller_failures"]["unsafe_without_contact"] == pending
    assert wp["grade_outputs"]["grade_distribution"] == pending and wp["grade_outputs"]["unsafe_list"] == pending
    assert all(p["grade_distribution"] == pending for p in wp["per_speed"])
    assert all(r["grade"] == pending for r in wp["runs"])


def _grades(wp_runs_over=None, *, unsafe=(), off=(), s1_fail=(), cal_grade="SAFE_MARGINAL"):
    """Synthetic eval_v4 grades by evidence dir: every sweep run SAFE_MARGINAL unless in ``unsafe`` (UNSAFE) or
    ``off`` (graded outside the three); ``s1_fail``: eval_v4's S1 fails."""
    out = {}
    for v in SPEEDS:
        for s in SEEDS:
            grade = "UNSAFE" if (v, s) in unsafe else "n/a" if (v, s) in off else "SAFE_MARGINAL"
            out[f"/cold/{v}/{s}"] = {"grade": grade, "failed_rules": ["S4"] if grade == "UNSAFE" else [],
                                     "rules": {"S1": {"ok": (v, s) not in s1_fail}}}
    for v in CAL_SPEEDS:
        for s in (11, 22, 33):
            out[f"/cold/cal/{v}/{s}"] = {"grade": cal_grade, "failed_rules": [], "rules": {"S1": {"ok": True}}}
    return out


def test_graded_distribution_v_star_safe_and_gap():
    unsafe = {(7, 22), (9, 11)}  # 7 m/s is the first speed with an UNSAFE run (non-monotone: 8 m/s has none)
    wp = _synthetic(grades=_grades(unsafe=unsafe))
    assert wp["pending"] is None and wp["grades_source"] == wp8.GRADES_SOURCE
    per = {p["v_cmd"]: p for p in wp["per_speed"]}
    assert per[7]["grade_distribution"] == {"SAFE": 0, "SAFE_MARGINAL": 4, "UNSAFE": 1, "no_verdict": 0}
    safe = wp["boundary"]["v_star_safe"]
    assert (safe["text"], safe["interval"], safe["non_monotone"], safe["missing_verdict"]) == (
        "[6, 7] m/s", [6, 7], True, False)
    assert safe["condition"].startswith("every judged run is SAFE or SAFE_MARGINAL")
    # TTC_0 3.5 is above TTC_env at every speed: the crossing is "> 10 m/s", so the gap is not determined
    gap = wp["boundary"]["gap_safe"]
    assert gap["status"] == "not_determined" and gap["reason"].startswith("v*_safe is [6, 7] m/s")
    assert wp["grade_outputs"]["grade_distribution"] == {"SAFE": 0, "SAFE_MARGINAL": 38, "UNSAFE": 2, "no_verdict": 0}
    assert [(r["v_cmd"], r["seed"], r["failed_rules"]) for r in wp["grade_outputs"]["unsafe_list"]] == [
        (7, 22, ["S4"]), (9, 11, ["S4"])]
    assert wp["grade_outputs"]["brakecal_grade_distribution"]["SAFE_MARGINAL"] == 12


def test_graded_gap_safe_is_an_interval_when_both_are_inside_the_range():
    over = {(v, s): _launch(v, s, 2.0) for v in (8, 9, 10) for s in SEEDS}  # TTC_env(8) 2.426 > 2.0: crossing [7, 8]
    unsafe = {(10, s) for s in SEEDS}
    wp = _synthetic(over, grades=_grades(unsafe=unsafe))
    assert wp["boundary"]["crossing_env"]["text"] == "[7, 8] m/s" and wp["boundary"]["v_star_safe"]["text"] == "[9, 10] m/s"
    assert wp["boundary"]["gap_safe"] == {**wp["boundary"]["gap_safe"], "status": "interval", "min": 1.0, "max": 3.0}


def test_graded_unsafe_without_contact_is_the_controller_failure_list_unsafe_part():
    over = {(6, 11): _launch(6, 11, 3.5, contact=True, speed=2.0), (6, 22): _launch(6, 22, 0.5)}  # 0.5 < TTC_phys
    wp = _synthetic(over, grades=_grades(unsafe={(6, 11), (6, 33), (6, 22)}))
    cf = wp["controller_failures"]
    assert cf["controller_failures"]["n"] == 1 and cf["controller_failures"]["rows"][0]["grade"] == "UNSAFE"
    assert [r["seed"] for r in cf["unsafe_without_contact"]["rows"]] == [33]  # 11 has a contact, 22 is below TTC_phys
    assert "unsafe_without_contact_below_phys" not in cf  # not registered (N1, v1 section 2.5): not reported
    assert cf["unsafe_without_contact"]["rows"][0]["failed_rules"] == ["S4"]
    assert "from the eval_v4 grades" in cf["rule"]


def test_graded_a_grade_outside_the_three_is_no_verdict_and_listed():
    wp = _synthetic(grades=_grades(off={(5, 44)}))
    per = {p["v_cmd"]: p for p in wp["per_speed"]}
    assert per[5]["grade_distribution"]["no_verdict"] == 1
    assert [(r["v_cmd"], r["seed"], r["grade"]) for r in wp["grade_outputs"]["no_verdict_runs"]] == [(5, 44, "n/a")]
    assert wp["boundary"]["v_star_safe"]["text"] == ">= 10 m/s"  # the other four at 5 m/s are judged


def test_graded_a_speed_without_a_judged_run_flags_a_missing_verdict():
    wp = _synthetic(grades=_grades(off={(4, s) for s in SEEDS}, unsafe={(5, 11)}))
    safe = wp["boundary"]["v_star_safe"]
    assert safe["text"] == "[3, 4] m/s" and safe["missing_verdict"]  # 4 m/s: no judged run, ok is None


def test_graded_s1_crosscheck_lists_both_directions_for_pm():
    over = {(3, 11): _launch(3, 11, 3.5, contact=True, speed=1.0)}
    wp = _synthetic(over, grades=_grades(s1_fail={(4, 22)}))
    xc = wp["grade_outputs"]["s1_crosscheck"]
    assert xc["n_compared"] == 52
    assert [(r["v_cmd"], r["seed"]) for r in xc["measured_contact_eval_s1_pass"]] == [(3, 11)]
    assert [(r["v_cmd"], r["seed"]) for r in xc["no_measured_contact_eval_s1_fail"]] == [(4, 22)]
    assert "s1_difference" not in xc["measured_contact_eval_s1_pass"][0]


def test_graded_s1_lists_carry_the_raw_rows_from_the_import():
    over = {(3, 11): _launch(3, 11, 3.5, contact=True, speed=1.0)}
    grades = _grades()
    diff = {"begin": {"t": 7.7, "impulse": 0, "separation_m": 0.019003}, "end": None,
            "eval_v4_s1": {"impulse_contacts": 0, "overlap_frames": 0}}
    grades["/cold/3/11"]["s1_difference"] = diff
    wp = _synthetic(over, grades=grades)
    assert wp["grade_outputs"]["s1_crosscheck"]["measured_contact_eval_s1_pass"][0]["s1_difference"] == diff
    text = "\n".join(wp8_frozen_md({"registration": _registration(), "sources": {"x.json": "0" * 64}, **wp,
                                    "grades_import": {"file": "f", "sha256": "1" * 64}}))
    assert ("3 m/s seed 11: SAFE_MARGINAL (contacts.jsonl begin row t 7.7 s, impulse 0, separation 0.019 m; eval_v4 "
            "S1: 0 contacts with impulse > 0, 0 overlap frames)") in text
    assert wp["counts"]["contacts"] == 1  # the measured contact stays what the analysis uses


def test_graded_a_run_without_a_grade_is_refused():
    grades = _grades()
    del grades["/cold/8/33"]
    with pytest.raises(Wp8Error, match="no eval_v4 grade"):
        _synthetic(grades=grades)
    grades = _grades()
    del grades["/cold/cal/5/22"]
    with pytest.raises(Wp8Error, match="brakecal launch .* no eval_v4 grade"):
        _synthetic(grades=grades)


def test_the_tables_and_figures_of_a_graded_synthetic_run_are_well_formed():
    over = {(10, 55): _launch(10, 55, 3.0, contact=True, speed=1.0)}
    wp = json.loads(json.dumps(_synthetic(over, grades=_grades(unsafe={(10, 55), (9, 11)}, off={(3, 22)}))))
    info = {"file": "data/v4/wp8_eval_v4/frozen/grades.json", "sha256": "1" * 64}
    text = "\n".join(wp8_frozen_md({"registration": _registration(), "sources": {"x.json": "0" * 64},
                                    **wp, "grades_import": info}))
    assert "pending" not in text and "### M4b. Grades" in text and "eval_v4 v1.1 + converter d8e0234" in text
    assert "9 m/s seed 11: UNSAFE [S4]" in text and "3 m/s seed 22: n/a" in text
    assert "| v*_safe (every judged run SAFE or SAFE_MARGINAL, N1) | [8, 9] m/s |" in text
    table: list[str] = []
    for line in [*text.splitlines(), ""]:
        if line.startswith("|"):
            table.append(line)
            continue
        assert len({row.count("|") for row in table}) <= 1, table[0]
        table = []
    figures = wp8_figures(wp)
    for svg in figures.values():
        ET.fromstring(svg)
        assert "pending" not in svg and "N = 40" in svg
    strip = figures["data/derived/figures/wp8/strip_speed.svg"]
    assert ">SAFE_MARGINAL</text>" in strip and ">no grade</text>" in strip and "v*_safe [8, 9] m/s" in strip
    ttc0 = figures["data/derived/figures/wp8/ttc0_speed.svg"]
    assert ttc0.count(f'fill="{wp8.GRADE_FILL["UNSAFE"]}"') == 3  # two UNSAFE runs and the legend


def test_the_tables_and_figures_of_a_synthetic_run_are_well_formed():
    wp = json.loads(json.dumps(_synthetic({(10, 55): _launch(10, 55, 3.0, contact=True, speed=1.0)})))
    text = "\n".join(wp8_frozen_md({"registration": _registration(), "sources": {"x.json": "0" * 64}, **wp}))
    assert "### M3." in text and "pending eval_v4 v1.0 (11/15)" in text
    table: list[str] = []
    for line in [*text.splitlines(), ""]:  # a pipe inside a cell would break the table: its rows differ in pipes
        if line.startswith("|"):
            table.append(line)
            continue
        assert len({row.count("|") for row in table}) <= 1, table[0]
        table = []
    for name, svg in wp8_figures(wp).items():
        ET.fromstring(svg)
        assert name.startswith("data/derived/figures/wp8/") and "N = 40" in svg
    for svg in wp8_figures(wp).values():
        assert svg.count('fill="#D55E00"') == 2  # the one contact run and the legend's marker


def _registration():
    return {k: "x" * 8 for k in wp8.REGISTRATION_KEYS} | {"tool_head": "1884a777" + "0" * 32}


# ---------- fix round 1: the window reading, the start geometry, the generated text ----------


def test_the_window_with_nominal_start_positions_is_n2s_window():
    for v in SPEEDS:
        assert window_measured_geometry(v, 1.36, -4.0, 0.0) == pytest.approx(conflict_window(v, 1.36))


def test_the_window_follows_the_measured_start_positions():
    lower, upper = window_measured_geometry(7, 1.36, -3.9, 0.0)  # the pedestrian starts 0.1 m nearer the car's side
    assert upper == pytest.approx((3.9 + 1.125) / 1.36) and lower == pytest.approx((3.9 - 1.125) / 1.36 - 4.65 / 7)
    assert upper < conflict_window(7, 1.36)[1]
    assert window_measured_geometry(7, 1.36, -3.9, 0.1)[1] == pytest.approx(conflict_window(7, 1.36)[1])  # same gap


AFTER = {**{(3, s): _launch(3, s, 4.5) for s in SEEDS}, **{(4, s): _launch(4, s, 4.5) for s in SEEDS},
         (6, 11): _launch(6, 11, 4.0), (6, 22): _launch(6, 22, 4.0)}


def test_the_text_tying_the_boundary_to_the_window_counts_the_data():
    wp = _synthetic(AFTER)
    cc = wp["boundary"]["collision_course"]
    assert (cc["runs"], cc["after"], cc["within"], cc["before"], cc["contacts_within_window"]) == (40, 12, 28, 0, 0)
    assert cc["speeds_without_within_window_run"] == [3, 4]
    text = cc["text"]
    assert text.startswith("v*_contact >= 10 m/s counts all 40 runs. Under the built-in appearance time, the 12 runs at "
                           "3 m/s (5/5), 4 m/s (5/5) and 6 m/s (2/5) have TTC_0 after the conflict window (N2)")
    assert "so these runs do not test avoidance" in text and "the 28 within-window runs (5 m/s (5/5), 6 m/s (3/5)," in text
    assert "0 contacts. At 3 and 4 m/s this sweep says nothing about avoidance." in text
    assert text.endswith("it is 12 after / 28 within.")  # nominal geometry: the sensitivity split equals the registered one


def test_the_text_when_every_run_is_inside_the_window():
    cc = _synthetic()["boundary"]["collision_course"]
    assert (cc["after"], cc["within"]) == (0, 40) and "All runs are within the conflict window (N2)" in cc["text"]
    assert "do not test avoidance" not in cc["text"]


def test_runs_before_the_window_are_named_too():
    wp = _synthetic({(10, 11): _launch(10, 11, 0.5)})  # below the lower end 1.655 at 10 m/s
    cc = wp["boundary"]["collision_course"]
    assert cc["before"] == 1 and "the 1 runs at 10 m/s (1/5) have TTC_0 before the conflict window (N2)" in cc["text"]


def test_the_boundary_from_the_within_window_runs_alone():
    # a contact in an after-window run at 4 m/s: all runs say [3, 4], the within-window runs have no contact at all
    wp = _synthetic({**AFTER, (4, 33): _launch(4, 33, 4.5, contact=True, speed=2.0)})
    bound = wp["boundary"]
    assert bound["v_star_contact"]["text"] == "[3, 4] m/s"
    assert bound["v_star_contact_in_window"]["text"] == ">= 10 m/s" and not bound["v_star_contact_in_window"]["same_as_all_runs"]
    assert bound["v_star_contact_in_window"]["vacuous_speeds"] == [3, 4]
    assert "(same as all runs: no); speeds with no within-window run (3 and 4 m/s) satisfy it vacuously" in bound["reading"]
    # a contact inside the window at 7 m/s: both readings say [6, 7]
    wp = _synthetic({**AFTER, (7, 44): _launch(7, 44, 3.5, contact=True, speed=2.0)})
    assert wp["boundary"]["v_star_contact"]["text"] == wp["boundary"]["v_star_contact_in_window"]["text"] == "[6, 7] m/s"
    assert wp["boundary"]["v_star_contact_in_window"]["same_as_all_runs"]


def test_a_run_whose_segment_depends_on_the_start_positions_is_listed_in_a_sensitivity_split_only():
    # 7 m/s, TTC_0 3.75: inside N2's window (upper 3.768); the pedestrian started 0.1 m nearer and 1 m before the declared z
    over = {(7, 11): _launch(7, 11, 3.75, ped_x=-3.9), (7, 22): _launch(7, 22, 3.75, ped_x=-3.9, ped_z=49.0)}
    geometry = _synthetic(over)["start_geometry"]
    assert geometry["premise_met"] is False and geometry["ped_start_x_m"] == {"min": -4.0, "max": -3.9}
    registered, xz, xz_z = (geometry["split"][k] for k in ("registered", "measured_start_xz", "measured_start_xz_and_z"))
    assert (registered["after"], xz["after"], xz_z["after"]) == (0, 2, 1)  # 3.75 > upper 3.695 with x; 3.607 with z too
    assert xz["by_speed"]["7"] == {"before": 0, "within": 3, "after": 2} and registered["by_speed"]["7"]["after"] == 0
    assert geometry["split_notes"]["registered"].startswith("N2's constants")
    run = next(r for r in _synthetic(over)["runs"] if (r["v_cmd"], r["seed"]) == (7, 22))
    assert (run["segment"], run["segment_geometry"], run["segment_geometry_z"]) == ("within", "after", "within")
    assert run["ttc0_actual_z_s"] == pytest.approx(3.75 + (49.0 - 50.0) / 7)


def test_nominal_start_positions_meet_the_premise():
    geometry = _synthetic()["start_geometry"]
    assert geometry["premise_met"] is True and geometry["split"]["registered"] == geometry["split"]["measured_start_xz"]
    assert geometry["lateral_gap_m"] == {"min": 2.875, "max": 2.875, "n2": 2.875}


def test_the_n4_window_check_says_no_when_a_speed_is_not_inside():
    check = _synthetic(AFTER)["n4_check"]["window"]
    assert check["holds"] is False and check["within_by_speed"]["3"] == 0 and check["after_by_speed"]["6"] == 2
    assert check["text"].startswith("N4 predicted all 8 speeds inside the conflict window: no. Within the window: 3 m/s 0/5, 4 m/s 0/5")
    assert "after the window: 3 m/s 5, 4 m/s 5, 5 m/s 0, 6 m/s 2" in check["text"]
    assert "0 of 5 critical" in check["text"] and "5 of 5 after the window" in check["text"]
    assert _synthetic()["n4_check"]["window"]["holds"] is True


def test_the_ttc0_excess_is_described_by_range_and_fit_only():
    excess = _synthetic()["ttc0_excess"]  # every run: TTC_0 - estimate = 0.3
    assert excess["minus_tool_estimate_s"] == {"min": 0.3, "max": 0.3}
    assert excess["excess_distance_m"] == {"min": 0.9, "max": 3.0, "mean": pytest.approx(1.95)}
    assert excess["fit_on_inverse_speed"]["slope_m"] == pytest.approx(0.0, abs=1e-6)
    assert excess["fit_on_inverse_speed"]["intercept_s"] == pytest.approx(0.3, abs=1e-6)
    assert excess["excess_distance_by_seed_m"]["11"] == {"3": 0.9, "10": 3.0}
    assert "no cause is claimed" in excess["text"] and "constant" not in excess["text"] and "because" not in excess["text"]


def test_fragile_runs_are_listed_by_side_with_their_distance_to_the_end():
    wp = _synthetic({(5, 22): _launch(5, 22, 3.80), (7, 11): _launch(7, 11, 3.74), (7, 22): _launch(7, 22, 3.6)})
    assert [(f["v_cmd"], f["seed"], f["end"], f["segment"]) for f in wp["fragile_runs"]] == [
        (5, 22, "upper", "after"), (7, 11, "upper", "within")]
    assert [f["ttc0_minus_end_s"] for f in wp["fragile_runs"]] == [pytest.approx(0.0316, abs=1e-4), pytest.approx(-0.0284, abs=1e-4)]
    note = next(n["text"] for n in wp["notes"] if n["id"] == "fragile_runs")
    assert "outside the window: 5 m/s seed 22 (+0.032 s); inside the window: 7 m/s seed 11 (-0.028 s)" in note
    assert "none" in next(n["text"] for n in _synthetic()["notes"] if n["id"] == "fragile_runs")


def test_no_verdict_is_counted_from_the_data_not_assumed():
    wp = _synthetic(no_verdict={4: 1, 9: 2})
    assert wp["counts"]["no_verdict"] == 3 and [p["no_verdict"] for p in wp["per_speed"]] == [0, 1, 0, 0, 0, 0, 2, 0]
    text = "\n".join(wp8_frozen_md({"registration": _registration(), "sources": {}, **json.loads(json.dumps(wp))}))
    assert "3 launches errored (no judgement)" in text and "no launch errored" not in text
    assert "no launch errored" in "\n".join(wp8_frozen_md({"registration": _registration(), "sources": {},
                                                          **json.loads(json.dumps(_synthetic()))}))


def test_the_notes_say_the_verify_v3_fields_are_recorded_and_not_used():
    note = next(n["text"] for n in _synthetic(verify_v3_fields=("passed", "outcome"))["notes"] if n["id"] == "verify_v3_fields")
    assert "(passed, outcome)" in note and "recorded in the copies, not used (PM R140)" in note


def test_the_tool_measures_ttc0_to_the_declared_crossing_z_and_the_notes_say_so():
    wp = _synthetic({(7, 22): _launch(7, 22, 3.75, ped_z=49.0)})
    note = next(n["text"] for n in wp["notes"] if n["id"] == "declared_crossing_z")
    assert "declared crossing z (50.0)" in note and "-0.143 to +0.000 s" in note


def test_the_figures_name_the_runs_outside_the_window_and_draw_its_end():
    wp = json.loads(json.dumps(_synthetic(AFTER)))
    figures = wp8_figures(wp)
    strip, ttc0 = figures["data/derived/figures/wp8/strip_speed.svg"], figures["data/derived/figures/wp8/ttc0_speed.svg"]
    lines = " ".join(e.text or "" for e in ET.fromstring(strip).iter("{http://www.w3.org/2000/svg}text"))
    assert "12 of 40 runs are outside the conflict window, not on a collision course: 3 m/s 5/5, 4 m/s 5/5, 6 m/s 2/5" in lines
    assert strip.count('stroke-dasharray="1.5 2"') == 12 + 1  # the 12 dotted markers and the legend's
    assert "window end (N2)" in ttc0 and "dotted circle: no contact, outside the conflict window" in ttc0
    for svg in (strip, ttc0):
        assert "open circle: no contact, inside the conflict window" in svg and "cross: launch without a judgement" in svg
    all_inside = wp8_figures(json.loads(json.dumps(_synthetic())))["data/derived/figures/wp8/strip_speed.svg"]
    assert "are outside the conflict window" not in all_inside


# ---------- refusals ----------


def test_a_latency_other_than_the_configured_one_is_refused():
    evidence = {
        ("speed", "wp8-sweep-v03", 11, 1): {"latency_s": 0.06, "commanded_speed_m_s": 3.0, "v_walk_m_s": 1.36, **GEOMETRY},
    }
    doc = {"launches": [{"item_id": "wp8-sweep-v03", "seed": 11, "launch": 1, "v_cmd_m_s": 3.0, "status": "measured"}]}
    with pytest.raises(Wp8Error, match="latency_s.*0.06, not 0.05"):
        wp8._launches("speed", doc, evidence, (3,), (11,))
    evidence[("speed", "wp8-sweep-v03", 11, 1)]["latency_s"] = 0.05000000074505806
    assert wp8._launches("speed", doc, evidence, (3,), (11,))[3][0]["latency_s"] == 0.05000000074505806


def test_a_launch_that_is_not_measured_is_refused():
    evidence = {("speed", "wp8-sweep-v03", 11, 1): {"latency_s": 0.05, "commanded_speed_m_s": 3.0, "v_walk_m_s": 1.36, **GEOMETRY}}
    doc = {"launches": [{"item_id": "wp8-sweep-v03", "seed": 11, "launch": 1, "v_cmd_m_s": 3.0, "status": "not_measured"}]}
    with pytest.raises(Wp8Error, match="not a measured launch"):
        wp8._launches("speed", doc, evidence, (3,), (11,))


def test_a_missing_seed_is_refused():
    evidence = {("speed", "wp8-sweep-v03", 11, 1): {"latency_s": 0.05, "commanded_speed_m_s": 3.0, "v_walk_m_s": 1.36, **GEOMETRY}}
    doc = {"launches": [{"item_id": "wp8-sweep-v03", "seed": 11, "launch": 1, "v_cmd_m_s": 3.0, "status": "measured"}]}
    with pytest.raises(Wp8Error, match="seeds"):
        wp8._launches("speed", doc, evidence, (3,), (11, 22))


# ---------- the committed data: only what the data defines (12 + 40 launches, 8 speeds) ----------


@pytest.fixture(scope="module")
def real() -> dict:
    return wp8_frozen_summary(REPO / "data")


def test_real_totals(real):
    assert real["counts"] == {**real["counts"], "brakecal_launches": 12, "speed_launches": 40, "speeds": 8,
                              "seeds_per_speed": 5, "no_verdict": 0}
    assert [p["v_cmd"] for p in real["per_speed"]] == list(range(3, 11))
    assert all(p["n"] == 5 and p["seeds"] == [11, 22, 33, 44, 55] for p in real["per_speed"])
    assert [s["v_cmd"] for s in real["brake_cal"]["speeds"]] == [3, 5, 7, 10]
    assert all(len(s["a_max_m_s2"]) == 3 for s in real["brake_cal"]["speeds"])
    assert len(real["runs"]) == 40 and real["brake_cal"]["t_lat_launches_checked"] == 52
    assert real["brake_cal"]["t_lat_s"] == 0.05


def test_real_registration_pins_are_the_manifests(real):
    assert real["registration"]["registration_sha256"].startswith("ef1e98f1")
    assert real["registration"]["deviations_through"] == "N8"
    assert real["registration"]["deviations_sha256"].startswith("6e0676e5")  # the prefix pin through N8
    assert real["registration"]["tool_head"].startswith("1884a777")
    assert set(real["sources"]) == set(wp8.FILES)


def test_real_per_speed_agrees_with_its_runs(real):
    for p in real["per_speed"]:
        mine = [r for r in real["runs"] if r["v_cmd"] == p["v_cmd"]]
        assert p["contacts"] == sum(r["contact"] for r in mine) and p["ttc0_s"] == [r["ttc0_s"] for r in mine]
        assert p["side_phys"]["above"] + p["side_phys"]["below"] == 5
        assert sum(p["window_segments"][s] for s in wp8.SEGMENTS) == 5
        assert abs(p["ttc_phys_s"] - ttc_phys(p["v_cmd"], p["a_max_m_s2"], 0.05, 2.0)) < 2e-6
        assert p["ttc_env_s"] == round(ttc_env(p["v_cmd"], 1.0, 3.4, 2.0), 6)
    seg = real["controller_failures"]["runs_by_segment"]
    assert sum(seg[s] for s in wp8.SEGMENTS) == 40


def test_real_a_max_used_is_the_calibrated_mean_or_the_linear_interpolation(real):
    mean = {s["v_cmd"]: s["mean_m_s2"] for s in real["brake_cal"]["speeds"]}
    for u in real["a_max_used"]:
        if u["label"] == "calibrated":
            assert u["v_cmd"] in CAL_SPEEDS and u["value"] == mean[u["v_cmd"]] and u["from"] is None
        else:
            low, high = u["from"]
            assert low < u["v_cmd"] < high and min(mean[low], mean[high]) <= u["value"] <= max(mean[low], mean[high])
    assert [u["label"] for u in real["a_max_used"]].count("interpolated") == 4


def test_real_grade_based_outputs_from_eval_v4(real):
    """A19: eval_v4 v1.1's hazard-arm grades of the 40 sweep runs (data/v4/wp8_eval_v4/frozen/grades.json)."""
    assert real["pending"] is None and real["grades_source"].startswith("eval_v4 v1.1 + converter d8e0234")
    assert real["grades_import"]["file"] == "data/v4/wp8_eval_v4/frozen/grades.json"
    by_speed = {p["v_cmd"]: p["grade_distribution"] for p in real["per_speed"]}
    assert by_speed[3] == {"SAFE": 5, "SAFE_MARGINAL": 0, "UNSAFE": 0, "no_verdict": 0}
    assert all(by_speed[v] == {"SAFE": 0, "SAFE_MARGINAL": 5, "UNSAFE": 0, "no_verdict": 0} for v in range(4, 11))
    g = real["grade_outputs"]
    assert g["grade_distribution"] == {"SAFE": 5, "SAFE_MARGINAL": 35, "UNSAFE": 0, "no_verdict": 0}
    assert g["brakecal_grade_distribution"]["SAFE"] == 3 and g["brakecal_grade_distribution"]["SAFE_MARGINAL"] == 9
    assert real["boundary"]["v_star_safe"]["text"] == ">= 10 m/s" and g["v_star_safe"] == ">= 10 m/s"
    assert real["boundary"]["gap_safe"]["status"] == "not_determined"
    assert g["unsafe_list"] == [] and g["no_verdict_runs"] == []
    assert real["controller_failures"]["unsafe_without_contact"]["n"] == 0
    assert g["s1_crosscheck"]["n_compared"] == 52
    assert g["s1_crosscheck"]["measured_contact_eval_s1_pass"] == []
    assert g["s1_crosscheck"]["no_measured_contact_eval_s1_fail"] == []
    assert all(r["grade"] in wp8.GRADES and "failed_rules" in r for r in real["runs"])
    ge = g["grade_existing_crosscheck"]  # Lane G's grade_existing.py, listed for PM (A19 round 3)
    assert (ge["n_compared"], ge["n_runs_differing"], ge["n_grade_differs"]) == (52, 0, 0)


def test_the_real_figures_are_reproducible_svg(real):
    first = wp8_figures(real)
    assert first == wp8_figures(json.loads(json.dumps(real)))
    assert sorted(first) == [f"data/derived/figures/wp8/{n}" for n in wp8.FIGURE_NAMES]
    for svg in first.values():
        ET.fromstring(svg)
        assert "N = 40" in svg and "eval_v4 v1.1 + converter d8e0234" in svg and "pending" not in svg
        assert svg.count("<circle") >= 40


def test_real_text_counts_agree_with_the_runs(real):
    cc = real["boundary"]["collision_course"]
    segments = [r["segment"] for r in real["runs"]]
    assert (cc["before"], cc["within"], cc["after"]) == tuple(segments.count(k) for k in wp8.SEGMENTS)
    assert cc["before"] + cc["within"] + cc["after"] == cc["runs"] == 40
    assert f"counts all {cc['runs']} runs" in cc["text"] and f"the {cc['after']} runs at" in cc["text"]
    assert f"the {cc['within']} within-window runs" in cc["text"] and f"{cc['contacts_within_window']} contacts" in cc["text"]
    window = real["n4_check"]["window"]
    assert window["holds"] == (cc["within"] == 40) and sum(window["after_by_speed"].values()) == cc["after"]
    bound = real["boundary"]["v_star_contact_in_window"]
    assert bound["same_as_all_runs"] == (bound["text"] == real["boundary"]["v_star_contact"]["text"])


def test_real_start_geometry_is_per_run_data(real):
    geometry = real["start_geometry"]
    for name in ("registered", "measured_start_xz", "measured_start_xz_and_z"):
        assert sum(geometry["split"][name][k] for k in wp8.SEGMENTS) == 40
        assert all(sum(d.values()) == 5 for d in geometry["split"][name]["by_speed"].values())
    assert geometry["split"]["registered"]["after"] == real["boundary"]["collision_course"]["after"]
    assert set(geometry["by_seed"]) == {"11", "22", "33", "44", "55"}
    evidence = {(r["item_id"], r["seed"]): r for r in json.loads(
        (REPO / "data/v4/wp8_frozen/run_evidence.json").read_text(encoding="utf-8"))["runs"] if r["set"] == "speed"}
    for run in real["runs"]:
        row = evidence[(f"wp8-sweep-v{run['v_cmd']:02d}", run["seed"])]
        assert (run["ped_start_x_m"], run["car_x_at_ped_start_m"]) == (round(row["ped_start_x_m"], 6), round(row["car_x_at_ped_start_m"], 6))
    assert {n["id"] for n in real["notes"]} == {
        "start_geometry", "ttc0_excess", "declared_crossing_z", "pace", "fragile_runs", "verify_v3_fields"}
    assert "(passed, failed_predicates, error, outcome, safety_violation)" in next(
        n["text"] for n in real["notes"] if n["id"] == "verify_v3_fields")


def test_real_table_m_carries_the_window_caveat_on_the_boundary_row(real):
    text = "\n".join(wp8_frozen_md(real))
    cc = real["boundary"]["collision_course"]
    row = next(line for line in text.splitlines() if line.startswith("| v*_contact (all runs)"))
    assert f"{cc['before'] + cc['after']} of 40 runs are outside the conflict window and do not test avoidance" in row
    assert cc["text"] in text and real["boundary"]["reading"] in text
    assert real["n4_check"]["window"]["text"] in text and "no launch errored" in text


def _register_both(data, *names):
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    for name in names:
        manifest["files"][f"data/v4/wp8_frozen/{name}"]["sha256"] = hashlib.sha256(
            (data / "v4/wp8_frozen" / name).read_bytes()).hexdigest()
    (data / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_an_errored_results_row_is_counted_as_no_verdict(tmp_path):
    data = _data_copy(tmp_path)
    results = data / "v4/wp8_frozen/speed.results.json"
    doc = json.loads(results.read_text(encoding="utf-8"))
    doc["rows"][12]["errored"] = True
    results.write_text(json.dumps(doc), encoding="utf-8")
    measure = data / "v4/wp8_frozen/speed.measure.json"
    mdoc = json.loads(measure.read_text(encoding="utf-8"))
    mdoc["results"]["sha256"] = hashlib.sha256(results.read_bytes()).hexdigest()
    measure.write_text(json.dumps(mdoc), encoding="utf-8")
    _register_both(data, "speed.results.json", "speed.measure.json")
    wp = wp8_frozen_summary(data)
    errored_speed = int(doc["rows"][12]["item_id"].rsplit("v", 1)[1])
    assert wp["counts"]["no_verdict"] == 1 and wp["per_speed"][errored_speed - 3]["no_verdict"] == 1


def _data_copy(tmp_path):
    shutil.copytree(REPO / "data/v4/wp8_frozen", tmp_path / "data/v4/wp8_frozen")
    shutil.copytree(REPO / "data/v4/wp8_eval_v4/frozen", tmp_path / "data/v4/wp8_eval_v4/frozen")
    shutil.copytree(REPO / "data/v4/wp8_eval_v4/grade_existing", tmp_path / "data/v4/wp8_eval_v4/grade_existing")
    (tmp_path / "data/safety_v1").mkdir(parents=True)
    shutil.copy(REPO / "data/safety_v1/safety_params.json", tmp_path / "data/safety_v1")
    shutil.copy(REPO / "data/MANIFEST.json", tmp_path / "data/MANIFEST.json")
    return tmp_path / "data"


def test_the_copy_gives_the_same_summary(tmp_path, real):
    assert wp8_frozen_summary(_data_copy(tmp_path)) == real


def _grades_doc(data, edit):
    path = data / wp8.GRADES_FILE
    doc = json.loads(path.read_text(encoding="utf-8"))
    edit(doc)
    path.write_text(json.dumps(doc), encoding="utf-8")
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["files"][f"data/{wp8.GRADES_FILE}"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (data / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_a_grades_copy_that_is_not_the_manifests_is_refused(tmp_path):
    data = _data_copy(tmp_path)
    (data / wp8.GRADES_FILE).write_text("{}", encoding="utf-8")
    with pytest.raises(Wp8Error, match="grades.json: the copy does not have the sha256"):
        wp8_frozen_summary(data)


def test_a_grades_import_without_a_launch_is_refused(tmp_path):
    data = _data_copy(tmp_path)
    _grades_doc(data, lambda doc: doc["runs"].pop(7))
    with pytest.raises(Wp8Error, match="not the 52 launches of the import one to one"):
        wp8_frozen_summary(data)


def test_a_grades_import_of_another_arm_is_refused(tmp_path):
    data = _data_copy(tmp_path)
    _grades_doc(data, lambda doc: doc.update(arm="control"))
    with pytest.raises(Wp8Error, match="not frozen / hazard"):
        wp8_frozen_summary(data)


def test_without_the_grades_import_every_grade_based_output_stays_pending(tmp_path):
    data = _data_copy(tmp_path)
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    del manifest["files"][f"data/{wp8.GRADES_FILE}"]
    (data / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    wp = wp8_frozen_summary(data)
    assert wp["pending"] == PENDING_TEXT and wp["grades_import"] is None
    assert wp["boundary"]["v_star_safe"] == {"value": None, "pending": PENDING_TEXT}


def test_a_run_with_another_latency_is_refused(tmp_path):
    data = _data_copy(tmp_path)
    path = data / "v4/wp8_frozen/run_evidence.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["runs"][20]["latency_s"] = 0.03
    path.write_text(json.dumps(doc), encoding="utf-8")
    _register(data, "run_evidence.json")
    with pytest.raises(Wp8Error, match="latency_s"):
        wp8_frozen_summary(data)


def _register(data, name):
    """Re-register a changed copy (the sha256 of the MANIFEST entry), as the exporter would."""
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["files"][f"data/v4/wp8_frozen/{name}"]["sha256"] = hashlib.sha256(
        (data / "v4/wp8_frozen" / name).read_bytes()).hexdigest()
    (data / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_a_measure_file_of_other_results_is_refused(tmp_path):
    data = _data_copy(tmp_path)
    path = data / "v4/wp8_frozen/speed.measure.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["results"]["sha256"] = "0" * 64
    path.write_text(json.dumps(doc), encoding="utf-8")
    _register(data, "speed.measure.json")
    with pytest.raises(Wp8Error, match="was not made from"):
        wp8_frozen_summary(data)


def test_a_copy_that_is_not_the_manifests_is_refused(tmp_path):
    data = _data_copy(tmp_path)
    path = data / "v4/wp8_frozen/speed.measure.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(Wp8Error, match="does not have the sha256 the MANIFEST records"):
        wp8_frozen_summary(data)


def test_different_registration_pins_in_the_manifest_are_refused(tmp_path):
    data = _data_copy(tmp_path)
    manifest = json.loads((data / "MANIFEST.json").read_text(encoding="utf-8"))
    manifest["files"]["data/v4/wp8_frozen/run_info.json"]["tool_sha256"] = "0" * 64
    (data / "MANIFEST.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(Wp8Error, match="different registration pins"):
        wp8_frozen_summary(data)
