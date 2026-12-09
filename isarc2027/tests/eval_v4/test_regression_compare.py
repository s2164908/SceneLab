"""The row categories of eval_v4/safety_regression.compare (DESIGN 2.5.5, WP5-safety-v3 §4; fix round 1)."""

from eval_v4 import safety_regression as SR

P = {"s3": [2.0, 1.5], "s2": [1.0], "s5": [3.4, 6.0], "s6": [1.5], "s7": [0.0], "edge": [3.1, 1.8],
     "water": [1.0, 0.5], "parallel": 1.8}


def vehicle_row(**kw):
    row = {"group": "stage31/cap8/x", "run_id": "r", "arm": "hazard", "grade": "SAFE", "s3_gap_m": 3.0, "s2_s": 0.5,
           "s5_drac": 2.0, "s6_ttc": 2.0, "s7_off_m": 0.0, "s4_v": None, "min_body_gap_m": 3.0}
    row.update(kw)
    return row


def ours(row, **kw):
    out = {k: row.get(k) for k in ("s3_gap_m", "s2_s", "s5_drac", "s6_ttc", "s7_off_m", "s4_v", "min_body_gap_m")}
    out.update(kw)
    return out


def test_equal_and_tolerances():
    row = vehicle_row()
    assert SR.compare(row, "SAFE", ours(row, s2_s=0.54, s5_drac=2.05, s3_gap_m=3.02), P)["category"] == "equal"
    assert SR.compare(row, "SAFE", ours(row, s2_s=0.55), P)["category"] == "unexplained"


def test_a_non_shortcut_field_outside_tolerance_is_never_borderline():
    row = vehicle_row(s6_ttc=1.51)  # near the 1.5 s line
    rec = SR.compare(row, "SAFE_MARGINAL", ours(row, s6_ttc=1.45), P)
    assert rec["category"] == "unexplained"


def test_grade_differs_with_every_field_within_tolerance():
    row = vehicle_row(s5_drac=3.39)
    assert SR.compare(row, "SAFE_MARGINAL", ours(row, s5_drac=3.41), P)["category"] == "borderline"
    far = vehicle_row()
    assert SR.compare(far, "SAFE_MARGINAL", ours(far), P)["category"] == "unexplained"


def test_s3_shortcut_only_when_the_episode_selection_differs():
    row = vehicle_row(s3_gap_m=3.15)
    assert SR.compare(row, "SAFE", ours(row, s3_gap_m=3.12), P)["category"] == "unexplained"  # both stops: no shortcut
    assert SR.compare(row, "SAFE", ours(row, s3_gap_m=None), P)["category"] == "shortcut"
    none = vehicle_row(s3_gap_m=None)
    assert SR.compare(none, "SAFE", ours(none, s3_gap_m=2.5), P)["category"] == "shortcut"


def test_e1_shortcut_but_not_the_support_or_parallel_gaps():
    row = {"group": "stage31/cap6/hazard-stop", "run_id": "r", "arm": "hazard", "grade": "SAFE_MARGINAL",
           "any_part_gap_m": 3.0998, "support_gap_m": 3.266}
    assert SR.compare(row, "SAFE", {"any_part_gap_m": 3.253, "support_gap_m": 3.266}, P)["category"] == "shortcut"
    # PM R175 / R-T8f: the support gap of an edge row is the same second category (the old verifier's field)
    assert SR.compare(row, "SAFE", {"any_part_gap_m": 3.253, "support_gap_m": 3.30}, P)["category"] == "shortcut"
    ctrl = {"group": "stage31/cap7/control-parallel", "run_id": "r", "arm": "control", "grade": "SAFE",
            "parallel_gap_m": 1.8067}
    # PM R178 (1): c7 control E4 rows outside tolerance: borderline within 0.02 m of 1.8 m, else listed with the tag
    far = dict(ctrl, parallel_gap_m=1.76, grade="SAFE_MARGINAL")  # neither value within 0.02 m of 1.8 m
    rec = SR.compare(far, "SAFE_MARGINAL", {"parallel_gap_m": 1.70}, P)
    assert rec["category"] == "listed" and rec["fields"][0]["tag"] == SR.LISTED_TAG
    assert SR.compare(ctrl, "SAFE_MARGINAL", {"parallel_gap_m": 1.73}, P)["category"] == "borderline"  # G's 1.8067
    assert SR.compare(ctrl, "SAFE_MARGINAL", {"parallel_gap_m": 1.784}, P)["category"] == "borderline"
    assert SR.compare(ctrl, "SAFE", {"parallel_gap_m": 1.80}, P)["category"] == "equal"


def test_r175_tags_the_rows_not_independent_of_the_old_verifier():
    assert SR.not_independent({"group": "stage31/cap6/hazard-stop", "arm": "hazard"})
    assert SR.not_independent({"group": "stage31/cap7/control-parallel", "arm": "control"})
    assert SR.not_independent({"group": "site/cap8/SAFE_STOP_PROTECTED_ACTOR", "arm": "hazard"})
    assert not SR.not_independent({"group": "site/cap8/control", "arm": "control"})
    rec = SR.compare(vehicle_row(group="stage31/cap9/SAFE_STOP_OBSTACLE"), "SAFE", ours(vehicle_row()), P)
    assert rec["independence_tag"] == SR.LISTED_TAG


def test_d7_rows_are_judged_by_d7_text_only_when_they_match_d7s_values():
    key = ("s31-b22676b34701649ad6b0", "hazard")  # o2-c9 seed 33: D7 states DRAC 1.62, TTC 3.484
    row = vehicle_row(run_id=key[0], s3_gap_m=None, s5_drac=0.0, s6_ttc=3.418)
    good = SR.compare(row, "SAFE", ours(row, s5_drac=1.622, s6_ttc=3.4839), P)
    assert good["category"] == "d7_text" and all(c["within"] for c in good["d7_check"].values())
    off = SR.compare(row, "SAFE", ours(row, s5_drac=1.70, s6_ttc=3.4839), P)  # 0.08 from D7's DRAC
    assert off["category"] == "unexplained" and off["d7_check"]["s5_drac"]["within"] is False
    other = SR.compare(row, "SAFE", ours(row, s5_drac=1.622, s6_ttc=3.4839, s2_s=0.9), P)  # a non-D7 field differs
    assert other["category"] == "unexplained"
    graded = SR.compare(row, "SAFE_MARGINAL", ours(row, s5_drac=1.622, s6_ttc=3.4839), P)
    assert graded["category"] == "unexplained"
    gap = ("s31-eb56f57c22a475a99340", "hazard")  # s31-c9/11: D7 states the obstacle gap 3.106 m
    row = vehicle_row(run_id=gap[0], grade="UNSAFE", s3_gap_m=3.1379)
    assert SR.compare(row, "UNSAFE", ours(row, s3_gap_m=3.1058), P)["category"] == "d7_text"
    assert SR.compare(row, "UNSAFE", ours(row, s3_gap_m=3.08), P)["category"] == "unexplained"
